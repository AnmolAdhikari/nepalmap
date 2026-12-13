"""Boundary data shipped with the package: provinces, districts and local units of Nepal."""
from __future__ import annotations

import gzip
import json
from functools import lru_cache
from importlib import resources

LEVELS = ("province", "district", "municipality")
_KEY = {"province": "provinces", "district": "districts", "municipality": "municipalities"}


@lru_cache(maxsize=1)
def _load() -> dict:
    path = resources.files("nepalmap") / "data" / "nepal.json.gz"
    with path.open("rb") as fh:
        data = json.loads(gzip.decompress(fh.read()).decode("utf-8"))
    for lv in ("provinces", "districts"):
        for u in data[lv]:
            u["id"] = u["name"]
    count: dict[str, int] = {}
    for u in data["municipalities"]:
        count[u["name"]] = count.get(u["name"], 0) + 1
    for u in data["municipalities"]:          # names that repeat across districts get the district added
        u["id"] = u["name"] if count[u["name"]] == 1 else f"{u['name']} ({u['district']})"
    return data


def level_name(level: str) -> str:
    lv = level.lower().rstrip("s")
    aliases = {"state": "province", "pradesh": "province", "प्रदेश": "province", "jilla": "district",
               "जिल्ला": "district", "local": "municipality", "palika": "municipality", "local level": "municipality",
               "gaunpalika": "municipality", "nagarpalika": "municipality", "पालिका": "municipality"}
    lv = aliases.get(lv, lv)
    if lv not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, not {level!r}")
    return lv


def units(level: str) -> list[dict]:
    """The records of one level: name, Nepali name, parent units, label point and outline rings."""
    return _load()[_KEY[level_name(level)]]


def source() -> str:
    return _load()["source"]


def table(level: str = "district"):
    """A table of the units at one level (no shapes): names in English and Nepali, parents, codes, area.

    >>> t = table("district"); len(t), t.loc[t.name == "Kathmandu", "name_ne"].item()
    (77, 'काठमाडौं')
    """
    import pandas as pd
    lv = level_name(level)
    rows = [{k: v for k, v in u.items() if k not in ("rings", "label", "aliases") and (k != "id" or
             lv == "municipality")} for u in units(lv)]
    return pd.DataFrame(rows)
