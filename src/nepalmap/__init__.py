"""nepalmap: maps of Nepal from your data in one line.

    import nepalmap
    nepalmap.plot(df, district="District", value="poverty")

Provinces (7), districts (77) and local units, with place names matched however they are written:
"Kavre", "काभ्रे", "Kavrepalanchok District", Preeti text, close misspellings.
"""
from ._data import source, table, units
from ._match import Match, key, match, match_one
from ._plot import geojson, plot, values_by_unit

__version__ = "0.1.0"
__all__ = ["plot", "match", "match_one", "standardize", "table", "geojson", "units", "source", "key", "Match",
           "values_by_unit", "__version__"]


def standardize(df, *, province=None, district=None, municipality=None, within=None):
    """Add official names to a table, so it joins cleanly with any other Nepal table.

    Adds ``<level>`` (official English name), ``<level>_ne`` (Nepali name, provinces and districts),
    ``province`` (for districts and local units), ``district`` (for local units) and ``<level>_match`` (how
    each name was matched). For local units, ``within=`` names a column of districts that settles names found
    in several districts.

    >>> import pandas as pd
    >>> out = standardize(pd.DataFrame({"d": ["Kavre", "चितवन"]}), district="d")
    >>> out[["district", "district_ne", "province", "district_match"]].values.tolist()
    [['Kavrepalanchok', 'काभ्रेपलाञ्चोक', 'Bagmati', 'alias'], ['Chitwan', 'चितवन', 'Bagmati', 'nepali']]
    """
    given = [(lv, c) for lv, c in (("province", province), ("district", district), ("municipality", municipality))
             if c is not None]
    if len(given) != 1:
        raise ValueError("give exactly one of province=, district= or municipality=")
    lv, col = given[0]
    m = match(df[col], lv, district=df[within] if within is not None else None)
    by_name = {u["id"]: u for u in units(lv)}
    out = df.copy()
    out[lv] = m["name"].values
    if lv != "municipality":
        out[f"{lv}_ne"] = [by_name[n]["name_ne"] if isinstance(n, str) else None for n in m["name"]]
    if lv == "municipality":
        out["district"] = [by_name[n]["district"] if isinstance(n, str) else None for n in m["name"]]
    if lv != "province":
        out["province"] = [by_name[n]["province"] if isinstance(n, str) else None for n in m["name"]]
    out[f"{lv}_match"] = m["how"].values
    return out
