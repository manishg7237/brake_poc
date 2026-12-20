"""SQLite FTS5 keyword search (BM25) with Porter stemming and a small automotive synonym expansion."""
from __future__ import annotations

import re

from ..database.db import Database

STOPWORDS = {"the", "a", "an", "is", "are", "of", "for", "to", "in", "on", "at", "and", "or", "what", "which", "how", "does", "do",
             "should", "i", "my", "me", "it", "be", "can", "when", "this", "that", "with", "from", "by", "any", "there", "if", "was", "could", "cause", "causes", "would", "why", "there", "about", "please", "tell", "specified", "used", "use", "using"}
SYNONYMS = {
    "squeak": ["squeal", "noise"], "squeaking": ["squeal"], "squealing": ["squeal"], "screech": ["squeal"],
    "light": ["lamp", "warning"], "lamp": ["light"], "warning": ["lamp", "light"],
    "replace": ["renew", "install"], "replacement": ["renew"], "change": ["renew"], "renew": ["replace"],
    "rotor": ["disc"], "rotors": ["disc"], "discs": ["disc"], "pads": ["pad"],
    "parking": ["handbrake", "hand"], "handbrake": ["parking"],
    "thickness": ["thick"], "minimum": ["min"], "min": ["minimum"], "wear": ["lining", "worn"],
    "inspect": ["check"], "inspection": ["check"], "check": ["inspect", "ensure"],
    "bled": ["bleed", "bleeding"], "type": ["piston", "monobloc", "construction"], "bleeding": ["bleed"], "torque": ["nm"], "tighten": ["torque"], "leak": ["leaks", "overflow"], "fluid": ["dot", "hygroscopic"],
}


def tokens(q: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", q.lower()) if t not in STOPWORDS]


def expand(q: str) -> list[str]:
    base = tokens(q)
    seen, out = set(), []
    for t in base:
        for x in [t] + SYNONYMS.get(t, []):
            if x not in seen:
                seen.add(x); out.append(x)
    return out


def to_match_query(q: str) -> str:
    return " OR ".join(f'"{t}"' for t in expand(q))


class KeywordSearch:
    def __init__(self, db: Database):
        self.db = db

    def search(self, query: str, k: int) -> list[tuple[str, float]]:
        return self.db.fts_search(to_match_query(query), k)
