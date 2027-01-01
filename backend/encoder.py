import json
from functools import cache, partial
from itertools import batched
from threading import Lock

import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from tokenizers import Padding, Tokenizer, Truncation

from backend import db
from backend.retrieval import Paper

REVISION = "233902d25c440f23af6f7d6e94d2946bac0bee0a"
WEIGHTS = "onnx/model_quint8_avx2.onnx"
MAX_LENGTH = 512

lock = Lock()


@cache
def load():
    download = partial(
        hf_hub_download,
        "cross-encoder/ms-marco-MiniLM-L6-v2",
        revision=REVISION,
        token=False,
    )
    tokenizer = Tokenizer.from_file(download("tokenizer.json"))
    tokenizer.truncation = Truncation(MAX_LENGTH)
    tokenizer.padding = Padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(download(WEIGHTS), options)
    return tokenizer.compile(), session


class EncoderError(RuntimeError):
    pass


def scores(topic: str, papers: list[Paper]) -> list[float]:
    # quantized scores depend on batch padding, so reuse only identical ordered pools.
    key = db.model_key(
        "minilm-v1", REVISION, WEIGHTS, MAX_LENGTH, topic,
        [(p.arxiv_id, p.version, p.title, p.abstract) for p in papers],
    )
    with db.key_lock(key):
        if cached := db.cached_model(key):
            return json.loads(cached)
        values = predict(topic, papers)
        db.save_model(key, json.dumps(values, allow_nan=False))
        return values


def predict(topic, papers):
    # native runtime exceptions don't share a common base class.
    try:
        return _predict(topic, papers)
    except Exception as exc:
        raise EncoderError("could not run minilm") from exc


def _predict(topic: str, papers: list[Paper]) -> list[float]:
    # keep one inference batch on the cpu even when searches overlap.
    with lock:
        tokenizer, session = load()
        values = []
        for batch in batched(papers, 8):
            pairs = [(topic, f"{p.title}. {p.abstract}") for p in batch]
            encoded = tokenizer.encode_batch(pairs)
            inputs = {
                "input_ids": np.array([e.ids for e in encoded], dtype=np.int64),
                "attention_mask": np.array([e.attention_mask for e in encoded], dtype=np.int64),
                "token_type_ids": np.array([e.type_ids for e in encoded], dtype=np.int64),
            }
            values.extend(session.run(None, inputs)[0].ravel().tolist())
        return values
