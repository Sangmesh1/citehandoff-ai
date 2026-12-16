"""Local MiniLM embeddings and exact cosine search for a small SQLite corpus."""

import hashlib
import heapq
import sqlite3
from functools import lru_cache
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import numpy as np

from ..config import BACKEND
from ..services import usage

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL = f"sentence-transformers/all-MiniLM-L6-v2@{REVISION}"
DIMENSIONS = 384
CACHE = BACKEND / "model-cache" / "all-MiniLM-L6-v2"
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "onnx/model.onnx": "6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452",
}


def _verified(path: Path, digest: str) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == digest


def prepare_model() -> None:
    """Explicit, one-time CLI download. Serving and publishing never need the network."""
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, digest in FILES.items():
        path = CACHE / Path(name).name
        if _verified(path, digest):
            continue
        url = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{REVISION}/{name}"
        with TemporaryDirectory(dir=CACHE) as tmp:
            download = Path(tmp) / path.name
            with urlopen(url, timeout=120) as response, download.open("wb") as target:
                copyfileobj(response, target)
            if not _verified(download, digest):
                raise ValueError("Unexpected MiniLM file checksum.")
            download.replace(path)


@lru_cache(maxsize=1)
def _runtime():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    if not all(_verified(CACHE / Path(name).name, digest) for name, digest in FILES.items()):
        raise FileNotFoundError("Run python -m app.cli prepare-search.")
    tokenizer = Tokenizer.from_file(str(CACHE / "tokenizer.json"))
    tokenizer.no_padding()
    tokenizer.enable_truncation(max_length=256)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(
        str(CACHE / "model.onnx"), options, providers=["CPUExecutionProvider"]
    )
    return tokenizer, session


def encode(texts: list[str]) -> np.ndarray:
    """Mean-pool all non-padding tokens, including overflow windows of long passages."""
    tokenizer, session = _runtime()
    pooled = np.zeros((len(texts), DIMENSIONS), dtype=np.float32)
    for index, text in enumerate(texts):
        first = tokenizer.encode(text)
        for window in (first, *first.overflowing):
            ids = np.asarray([window.ids], dtype=np.int64)
            inputs = {
                "input_ids": ids,
                "attention_mask": np.ones_like(ids),
                "token_type_ids": np.zeros_like(ids),
            }
            hidden = session.run(["last_hidden_state"], inputs)[0]
            usage.embedding_window(len(window.ids))
            pooled[index] += hidden[0].sum(axis=0)
    return pooled


def embeddings(texts: list[str]) -> np.ndarray:
    with usage.call("embed", usage.EMBEDDER, "none"):
        matrix = np.asarray(encode(texts), dtype="<f4")
        if matrix.shape != (len(texts), DIMENSIONS):
            raise ValueError("Unexpected embedding dimensions.")
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        if not np.isfinite(norms).all() or (norms == 0).any():
            raise ValueError("Invalid embedding.")
        return (matrix / norms).astype("<f4", copy=False)


def search(db: sqlite3.Connection, query: np.ndarray, at: str) -> list[tuple[int, float]]:
    rows = db.execute(
        """SELECT p.id, v.model, v.dimensions, v.embedding
           FROM approved_passages p JOIN passage_vectors v ON v.passage_id = p.id
           WHERE p.expires_at IS NULL OR p.expires_at > ?""",
        (at,),
    )

    def scores():
        for row in rows:
            if row["model"] != MODEL or row["dimensions"] != DIMENSIONS:
                raise ValueError("Reindex the published passages before changing models.")
            vector = np.frombuffer(row["embedding"], dtype="<f4")
            score = float(query @ vector)
            if not np.isfinite(score):
                raise ValueError("Invalid stored embedding.")
            yield row["id"], max(-1.0, min(1.0, score))

    return heapq.nsmallest(10, scores(), key=lambda pair: (-pair[1], pair[0]))
