import os
from threading import Lock

import requests


class ModelError(RuntimeError):
    pass


def provider():
    name = os.getenv("OHARA_PROVIDER", "ollama").strip().lower()
    if name not in {"ollama", "openai"}:
        raise ModelError("Set OHARA_PROVIDER to ollama or openai.")
    return name


def model_for(stage):
    reasoning = stage in ("synthesis", "guide")
    if provider() == "ollama":
        return os.getenv(f"OHARA_OLLAMA_{stage.upper()}_MODEL", "gemma3:4b")
    default = "gpt-6.1-terra" if reasoning else "gpt-6-luna"
    return os.getenv(f"OHARA_{stage.upper()}_MODEL", default)


def enabled():
    return provider() == "ollama" or bool(os.getenv("OPENAI_API_KEY"))


# keep the laptop gpu on one request at a time, even across searches.
_lock = Lock()
_URL = "http://127.0.0.1:11434/api"


def local_parse(model, instructions, data, schema, tokens, stats):
    with _lock, requests.Session() as session:
        session.trust_env = False
        try:
            tags = session.get(f"{_URL}/tags", timeout=5, allow_redirects=False)
            tags.raise_for_status()
            installed = {m["name"] for m in tags.json()["models"]
                         if not m.get("remote_model") and not m.get("remote_host")}
            if model not in installed or "cloud" in model.lower():
                raise ModelError(f"Install the local Ollama model {model} first.")
            response = session.post(
                f"{_URL}/chat", timeout=(5, 300), allow_redirects=False,
                json={
                    "model": model, "stream": False, "think": False,
                    "messages": [{"role": "system", "content": instructions},
                                 {"role": "user", "content": data}],
                    "format": schema.model_json_schema(),
                    "options": {"temperature": 0, "num_ctx": 8192, "num_predict": tokens},
                },
            )
            response.raise_for_status()
            result = response.json()
            content = result["message"]["content"]
            stats["load_ns"] += result.get("load_duration", 0)
        except requests.Timeout as exc:
            raise ModelError(f"Ollama timed out running {model}.") from exc
        except (requests.RequestException, KeyError, TypeError) as exc:
            raise ModelError(f"Check Ollama on port 11434 and the local model {model}.") from exc
    if not result.get("done") or result.get("done_reason") == "length":
        raise ValueError("incomplete local model output")
    return schema.model_validate_json(content)
