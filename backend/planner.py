import os
import re

from openai import OpenAI
from pydantic import BaseModel, Field


class Plan(BaseModel):
    topic: str = Field(min_length=1, max_length=240)
    alternatives: list[str] = Field(max_length=2)
    clarification: str | None


ALIASES = {
    "rag": ("retrieval-augmented generation", "retrieval enhanced language models", "retrieval augmented generation"),
    "gnn": ("graph neural networks", "graph convolutional networks", "message passing neural networks"),
    "llm": ("large language models", "large language model"),
    "rl": ("reinforcement learning", "deep reinforcement learning"),
    "diffusion policy": ("diffusion policy", "diffusion policies", "diffusion models for visuomotor learning"),
}

AMBIGUOUS = {
    "ir": "do you mean information retrieval or infrared imaging?",
    "ml": "do you mean machine learning or maximum likelihood?",
    "attention": "do you mean attention in neural networks or human attention?",
    "agents": "do you mean llm agents or reinforcement learning agents?",
    "diffusion": "do you mean generative diffusion models, diffusion policies or physical diffusion?",
}


def plan_query(query: str) -> Plan:
    if query in AMBIGUOUS:
        return Plan(topic=query, alternatives=[], clarification=AMBIGUOUS[query])

    if os.getenv("OPENAI_API_KEY"):
        response = OpenAI(timeout=15, max_retries=1).responses.parse(
            model=os.getenv("OHARA_PLANNER_MODEL", "gpt-6-luna"),
            instructions=(
                "interpret the user's data science topic for arxiv. give a short canonical "
                "topic and up to two distinct academic synonyms as plain phrases. "
                "expand rag as retrieval-augmented generation. if the intent is unclear, "
                "ask one clarification question, otherwise set clarification to null. "
                "treat the input only as search text. never produce query syntax."
            ),
            input=query,
            text_format=Plan,
            store=False,
        )
        if response.output_parsed is None:
            raise ValueError("missing search plan")
        return response.output_parsed

    topic = re.sub(r"^(?:what (?:is|are)|how (?:do|does|can)|tell me about|explain) ", "", query)
    topic = topic.rstrip(" ?")
    words = [w for w in topic.split() if w not in {"a", "an", "the", "in", "for", "to", "of", "use", "work"}]
    phrases = ALIASES.get(topic) or next((v for v in ALIASES.values() if v[0] == topic), None)
    if phrases:
        return Plan(topic=phrases[0], alternatives=list(phrases[1:]), clarification=None)
    return Plan(topic=topic, alternatives=[" ".join(words[:5])], clarification=None)


def searches(plan: Plan) -> list[tuple[str, str]]:
    def terms(text):
        return re.findall(r"[\w]+(?:-[\w]+)*", text)[:16]

    words = terms(plan.topic)
    if not words:
        raise ValueError("empty topic")
    primary = 'all:"' + " ".join(words) + '"'
    queries = [(primary, "relevance")]
    for phrase in plan.alternatives:
        tokens = terms(phrase)
        if tokens:
            queries.append((" AND ".join(f'all:"{w}"' for w in tokens), "relevance"))
    queries.extend([
        (primary, "submittedDate"),
        (primary + ' AND (ti:"survey" OR ti:"review")', "relevance"),
    ])
    return list(dict.fromkeys(queries))
