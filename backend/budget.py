import json
import os
import time
from collections import Counter
from decimal import Decimal, InvalidOperation
from threading import Lock
from uuid import uuid4

from openai import APIConnectionError, APIStatusError, OpenAI
from sqlalchemy import text

from backend import db, models

# standard short-context rates in billionths of a dollar per token.
RATES = {"gpt-6-luna": (100, 500), "gpt-6.1-terra": (1000, 5000)}


class BudgetError(Exception):
    pass


class Budget:
    def __init__(self, search_id=None):
        self.id = search_id or uuid4().hex
        self.spent = 0
        self.lock = Lock()
        self.stats = Counter()
        self.validation_errors = Counter()

    def invalid_output(self, stage, error, retry):
        with self.lock:
            self.validation_errors[f"{stage}: {error}"] += 1
            self.stats["retries"] += int(retry)

    def parse(self, stage, *, model, instructions, input, text_format, max_output_tokens):
        if models.provider() == "ollama":
            self.stats[f"{stage}_calls"] += 1
            return models.local_parse(model, instructions, input, text_format, max_output_tokens, self.stats)
        if model not in RATES:
            raise BudgetError("No verified price for the selected model.")
        try:
            limit = Decimal(os.getenv("MAX_SEARCH_COST_USD", "0.10"))
            if not limit.is_finite() or limit < 0:
                raise ValueError
        except (InvalidOperation, ValueError) as exc:
            raise BudgetError("Invalid MAX_SEARCH_COST_USD setting.") from exc

        # reserve one token per utf-8 byte plus room for schema and request framing.
        size = len(json.dumps([instructions, input, text_format.model_json_schema()]).encode())
        input_bound = size + 2048
        if input_bound > 272_000:
            raise BudgetError("Input exceeds the supported short-context price tier.")
        incoming, outgoing = RATES[model]
        reserve = input_bound * incoming + max_output_tokens * outgoing
        with OpenAI(timeout=15 if stage == "planner" else 90, max_retries=0) as client:
            for attempt in range(2):
                with self.lock:
                    if Decimal(self.spent + reserve).scaleb(-9) > limit:
                        raise BudgetError("Search budget exhausted before " + stage + ".")
                    with db.engine.begin() as conn:
                        row = conn.execute(text(
                            "INSERT INTO api_usage (search_id, stage, model, status, cost_nano_usd) "
                            "VALUES (:id, :stage, :model, 'unconfirmed', :cost)"
                        ), dict(id=self.id, stage=stage, model=model, cost=reserve)).lastrowid
                    self.spent += reserve
                try:
                    response = client.responses.parse(
                        model=model, instructions=instructions, input=input, text_format=text_format,
                        max_output_tokens=max_output_tokens, service_tier="default", store=False,
                    )
                except (APIConnectionError, APIStatusError) as exc:
                    if attempt or (isinstance(exc, APIStatusError) and exc.status_code not in (408, 409, 429)
                                   and exc.status_code < 500):
                        raise
                    time.sleep(1)
                    continue

                usage = response.usage
                if usage is not None:
                    cost = usage.input_tokens * incoming + usage.output_tokens * outgoing
                    with self.lock:
                        self.spent += cost - reserve
                    with db.engine.begin() as conn:
                        conn.exec_driver_sql(
                            "UPDATE api_usage SET input_tokens=?, output_tokens=?, cost_nano_usd=?, "
                            "status='reported' WHERE id=?",
                            (usage.input_tokens, usage.output_tokens, cost, row),
                        )
                if response.status != "completed" or response.output_parsed is None:
                    raise ValueError("incomplete structured response")
                return response.output_parsed
