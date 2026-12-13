"""Match the place names in your data to official names, however they were written.

"Kavre", "Kabhrepalanchok", "काभ्रे", "KAVREPALANCHOK " and "Kavrepalanchok district" are the same district.
Names are compared after cleaning (case, spaces, the words "district"/"जिल्ला", Preeti or broken Unicode),
then through a list of known alternative spellings, then by close spelling. Every match says how it was made,
so a wrong guess is easy to spot.
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass, field

from ._data import level_name, units

_DEV = re.compile(r"[ऀ-ॿ]")
_DROP = re.compile(r"\b(district|districts|jilla|province|pradesh|state|no|number|rural|municipality|"
                   r"metropolitan|sub|city|gaunpalika|gaupalika|nagarpalika|mahanagarpalika|upamahanagarpalika)\b")
_DROP_NE = re.compile(r"(जिल्ला|प्रदेश|गाउँपालिका|नगरपालिका|उपमहानगरपालिका|महानगरपालिका|नं\.?)")
TOTALS = {"total", "grandtotal", "nepal", "all", "alldistricts", "allprovinces", "sum", "जम्मा", "कुल", "नेपाल",
          "जम्माजम्मी", "सबै"}
_NE_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _clean_text(s: str) -> str:
    s = unicodedata.normalize("NFC", str(s)).strip()
    try:                                     # Preeti, romanized or broken Unicode Nepali -> clean Unicode
        import shuddha
        if not _DEV.search(s) and re.search(r"[\]\[{}'\"|]|[a-z][A-Z]", s):
            s = shuddha.fix(s, roman=False)
        elif _DEV.search(s):
            s = shuddha.normalize(s)
    except ImportError:
        pass
    return s


def key(s) -> str:
    """The comparison key of a name: lower case, no spaces or punctuation, no words like "district"."""
    if s is None or (isinstance(s, float) and s != s):
        return ""
    s = _clean_text(s).translate(_NE_DIGITS)
    if _DEV.search(s):
        s = _DROP_NE.sub("", s)
        return re.sub(r"[^ऀ-ॿ0-9]", "", s)
    s = s.lower().replace("&", " and ")
    s = re.sub(r"[()\[\],.\-_/]", " ", s)
    s = _DROP.sub(" ", s)
    return re.sub(r"[^a-z0-9]", "", s)


@dataclass
class Match:
    """How one value in your data was matched."""
    value: object
    name: str | None
    how: str            # "exact", "alias", "nepali", "number", "close", "total", "empty" or "no match"
    score: float = 1.0
    suggestions: list = field(default_factory=list)


def _index(level: str):
    """key -> list of (unit id, how). Several ids only for local units whose names repeat across districts."""
    idx: dict[str, list] = {}

    def add(k, uid, how):
        lst = idx.setdefault(k, [])
        if all(uid != u for u, _ in lst):
            lst.append((uid, how))
    for u in units(level):
        add(key(u["name"]), u["id"], "exact")
        if u["id"] != u["name"]:
            add(key(u["id"]), u["id"], "exact")
        for a in u.get("aliases", []):
            add(key(a), u["id"], "alias")
        if u.get("name_ne"):
            add(key(u["name_ne"]), u["id"], "nepali")
        if "number" in u:
            add(str(u["number"]), u["id"], "number")
    return idx


def _pick(cands, level, district):
    """Choose among local units with the same name using the district, if one was given."""
    if level != "municipality" or district is None or (isinstance(district, float) and district != district):
        return cands if len(cands) == 1 else None
    d = match_one(district, "district")
    if d.name is None:
        return cands if len(cands) == 1 else None
    by_id = {u["id"]: u for u in units("municipality")}
    hit = [c for c in cands if by_id[c[0]]["district"] == d.name]
    return hit if len(hit) == 1 else None


def match_one(value, level: str = "district", *, cutoff: float = 0.82, district=None) -> Match:
    """Match one name. For local units, ``district`` settles names that exist in several districts."""
    lv = level_name(level)
    k = key(value)
    if not k:
        return Match(value, None, "empty", 0.0)
    if k in TOTALS:
        return Match(value, None, "total", 0.0)
    idx = _index(lv)
    if k in idx:
        got = _pick(idx[k], lv, district)
        if got:
            return Match(value, got[0][0], got[0][1])
        how = "other district" if len(idx[k]) == 1 else "ambiguous"
        return Match(value, None, how, 0.0, [c for c, _ in idx[k]])
    close = difflib.get_close_matches(k, list(idx), n=3, cutoff=0.6)
    names = list(dict.fromkeys(c for kk in close for c, _ in idx[kk]))
    if close:
        score = difflib.SequenceMatcher(None, k, close[0]).ratio()
        second = difflib.SequenceMatcher(None, k, close[1]).ratio() if len(close) > 1 else 0.0
        got = _pick(idx[close[0]], lv, district)
        if score >= cutoff and score - second >= 0.05 and got:
            return Match(value, got[0][0], "close", round(score, 3), [n for n in names if n != got[0][0]])
    return Match(value, None, "no match", 0.0, names)


def match(values, level: str = "district", *, cutoff: float = 0.82, district=None):
    """Match each value to an official name. Returns a table: value, name, how, score, suggestions.

    ``how`` is "exact", "alias", "nepali", "number", "close" (a misspelling; check it), "total" (a totals row
    such as "Grand Total"), "empty", "ambiguous" (a local-unit name found in several districts: pass
    ``district=``, a column of district names), "other district" (the name exists, but not in the district
    given) or "no match".

    >>> t = match(["Kavre", "काठमाडौं", "Lalitpur district", "Grand Total", "Chitwann"])
    >>> list(zip(t["name"].fillna("-"), t["how"]))
    [('Kavrepalanchok', 'alias'), ('Kathmandu', 'nepali'), ('Lalitpur', 'exact'), ('-', 'total'), ('Chitwan', 'close')]
    """
    import pandas as pd
    vals = list(values.tolist() if hasattr(values, "tolist") else values)
    dists = list(district.tolist() if hasattr(district, "tolist") else district) if district is not None \
        else [None] * len(vals)
    cache: dict = {}
    rows = []
    for v, d in zip(vals, dists, strict=True):
        kk = (key(v), key(d) if d is not None else None, v if not isinstance(v, str) else None)
        if kk not in cache:
            cache[kk] = match_one(v, level, cutoff=cutoff, district=d)
        m = cache[kk]
        rows.append({"value": v, "name": m.name, "how": m.how, "score": m.score,
                     "suggestions": ", ".join(m.suggestions)})
    return pd.DataFrame(rows, index=values.index if isinstance(values, pd.Series) else None)
