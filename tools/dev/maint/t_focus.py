"""Personal list checks using synthetic results and a temporary save file."""
import sys
import tempfile
import types
from pathlib import Path

pkg = types.ModuleType("jlpt_progress")
pkg.__path__ = [str(Path(__file__).resolve().parents[3])]
sys.modules["jlpt_progress"] = pkg
from jlpt_progress import focus

cat = ("猫", "ねこ")
dog = ("犬", "いぬ")
today = ("今日", "きょう")
other = ("今日", "こんにち")
results = {
    "N5": {"known_words": [(*dog, None)], "missing_words": [cat, today]},
    "frequency": {"entries": [(1, *cat, 10), (2, *other, None), (3, "字", "じ", 11),
                              (20001, "外", "そと", 12)],
                  "found_ranks": {1}, "suspended_ranks": {2}},
}
sources, known = focus.catalog(results)
assert sources[cat] == ["N5", "#1"]
assert set(sources) == {dog, cat, today, other}
assert known == {dog, cat, other}

index = focus.index_words(sources)
text = "1. 猫、犬\n猫,今日、未収録"
new, repeats, options, missing = focus.match(text, index, {dog})
assert new == {cat} and repeats == 2 and missing == ["未収録"]
assert options == {"今日": [today, other]}
assert focus.match(text, index, {dog}, {"今日": today})[0] == {cat, today}
assert focus.match("ネコ\n今日\tきょう", index, set())[0] == {cat, today}
assert focus.match("今日\tいぬ", index, set())[3] == ["今日\tいぬ"]

with tempfile.TemporaryDirectory() as tmp:
    focus.PATH = Path(tmp) / "focus.json"
    assert not focus.load().words
    item = focus.Focus("復習", "#88aa00", "#1155dd", {cat, dog})
    focus.save(item)
    assert focus.load() == item
    focus.save(focus.Focus())
    assert not focus.load().words
print("Personal list checks passed.")
