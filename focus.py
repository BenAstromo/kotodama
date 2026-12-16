"""One personal list, keyed by spelling and reading, independent of deck order."""
from __future__ import annotations

import json
import os
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .jlpt_data import LEVELS
from .overrides import USER_DIR

PATH = Path(USER_DIR) / "focus.json"


@dataclass
class Focus:
    name: str = "My words"
    fill: str = "#63edff"
    glow: str = "#9970ff"
    words: set = field(default_factory=set)


def load():
    if not PATH.exists():
        return Focus()
    data = json.loads(PATH.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or not isinstance(data.get("name"), str)
            or not all(isinstance(data.get(k), str) and re.fullmatch("#[0-9a-fA-F]{6}", data[k])
                       for k in ("fill", "glow"))
            or not isinstance(data.get("words"), list)
            or not all(isinstance(p, list) and len(p) == 2 and all(isinstance(s, str) for s in p)
                       for p in data["words"])):
        raise ValueError("Invalid word list")
    return Focus(data["name"], data["fill"], data["glow"], set(map(tuple, data["words"])))


def save(focus):
    PATH.parent.mkdir(exist_ok=True)
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(vars(focus), words=sorted(focus.words)),
                              ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, PATH)


def catalog(results):
    """Use the same snapshot as the bars, including manual marks and held loans."""
    sources, known = {}, set()
    for level in LEVELS:
        rows = results.get(level, {})
        for d, r, _ in rows.get("known_words", ()):
            sources.setdefault((d, r), []).append(level)
            known.add((d, r))
        for pair in rows.get("missing_words", ()):
            sources.setdefault(tuple(pair), []).append(level)
    freq = results.get("frequency") or {}
    suspended = freq.get("suspended_ranks", set())
    found = freq.get("found_ranks", set())
    for rank, d, r, nid in freq.get("entries", ()):
        if rank > 20000 or rank - 1 in suspended:
            continue
        sources.setdefault((d, r), []).append(f"#{rank:,}")
        if nid is not None or rank - 1 in found:
            known.add((d, r))
    return sources, known


def norm(s):
    return unicodedata.normalize("NFKC", s).strip().casefold()


def hira(s):
    return "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in norm(s))


def index_words(words):
    written, readings = defaultdict(set), defaultdict(set)
    for pair in words:
        written[norm(pair[0])].add(pair)
        readings[hira(pair[1])].add(pair)
    return written, readings


def match(text, index, selected, choices=None):
    """Prefer exact spellings. Never guess among homographs or homophones."""
    written, readings = index
    choices = choices or {}
    new, ambiguous, missing = set(), {}, []
    repeats = 0
    for raw in re.split(r"[\n,、，;；]+", text):
        token = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", raw).strip(' \r\t"「」\ufeff')
        if not token:
            continue
        word, _, reading = token.partition("\t")
        hits = written.get(norm(word)) or readings.get(hira(word), set())
        if reading:
            hits = {p for p in hits if hira(p[1]) == hira(reading)}
        if len(hits) > 1:
            ambiguous[token] = sorted(hits)
            if choices.get(token) not in hits:
                continue
            hits = {choices[token]}
        if not hits:
            missing.append(token)
        else:
            pair = next(iter(hits))
            if pair in selected or pair in new:
                repeats += 1
            else:
                new.add(pair)
    return new, repeats, ambiguous, missing
