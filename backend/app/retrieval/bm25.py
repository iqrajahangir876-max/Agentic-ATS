"""BM25 keyword retrieval (rank_bm25)."""
from __future__ import annotations

import re

import numpy as np
from rank_bm25 import BM25Okapi

from ..parsing.skills import find_skills

STOP = set(
    "a an the and or of to in on for with at by from as is are was were be been this that these those it its we you "
    "our your their they i my me he she his her will would should can could may might must have has had do does did "
    "not no yes all any each other some such than too very s t just about into over under also more most etc using "
    "use used work worked working role team strong experience years year plus including include".split()
)
_TOKEN = re.compile(r"[a-z0-9+#.]+")


def tokenize(text: str) -> list[str]:
    toks = [t.strip(".") for t in _TOKEN.findall(text.lower())]
    toks = [t for t in toks if t and t not in STOP and len(t) > 1 or t in ("c", "r")]
    # add canonical skill tokens so "k8s" and "Kubernetes" match each other
    toks += ["skill_" + c.lower().replace(" ", "_") for c, *_ in find_skills(text, skills_context=True)]
    return toks


class BM25Index:
    model_id = "bm25-okapi"

    def __init__(self, tokenized_docs: list[list[str]]):
        self.tokenized = tokenized_docs
        self.bm25 = BM25Okapi(tokenized_docs) if tokenized_docs else None

    def scores(self, query: str) -> np.ndarray:
        if not self.bm25:
            return np.zeros(0)
        return np.asarray(self.bm25.get_scores(tokenize(query)), dtype=float)
