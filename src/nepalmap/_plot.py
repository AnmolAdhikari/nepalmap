"""Draw a map of Nepal coloured by your data, in one call."""
from __future__ import annotations

import math
import warnings

from ._data import level_name, source, units
from ._match import match

_NE = str.maketrans("0123456789", "०१२३४५६७८९")
ASPECT = 1 / math.cos(math.radians(28.3))       # degrees of longitude are shorter than latitude in Nepal


def _guess(data, province, district, municipality):
    given = [(lv, c) for lv, c in (("province", province), ("district", district), ("municipality", municipality))
             if c is not None]
    if len(given) > 1:
        raise ValueError("give only one of province=, district= or municipality=")
    if given:
        return given[0]
    if data is not None and hasattr(data, "columns"):
        for c in data.columns:
            lc = str(c).lower()
            for lv in ("municipality", "district", "province"):
                if lv in lc or (lv == "province" and lc in ("state", "pradesh")):
                    return lv, c
    raise ValueError("say which column holds the place names, e.g. nepalmap.plot(df, district='District', "
                     "value='poverty')")


def _as_numbers(vals):
    """A text column that holds numbers ("64.10%", "1,234") is read as numbers, with a warning."""
    import pandas as pd
    if vals.dtype != object and not pd.api.types.is_string_dtype(vals):
        return vals
    txt = vals.dropna().astype(str).str.strip()
    if txt.empty:
        return vals
    cleaned = txt.str.replace(r"[,%\s]", "", regex=True).str.replace("−", "-")
    num = pd.to_numeric(cleaned, errors="coerce")
    if num.notna().mean() >= 0.9:
        bad = txt[num.isna()]
        warnings.warn(f"'{vals.name}' holds numbers stored as text (e.g. {txt.iloc[0]!r}); read as numbers"
                      + (f", {len(bad)} value(s) that are not numbers left blank: {list(bad.unique()[:3])}"
                         if len(bad) else ""), stacklevel=4)
        out = pd.to_numeric(vals.astype(str).str.strip().str.replace(r"[,%\s]", "", regex=True)
                            .str.replace("−", "-"), errors="coerce")
        return out.where(vals.notna())
    return vals


SPLIT_2015 = {"nawalparasi": ("Nawalpur", "Parasi"), "rukum": ("Rukum East", "Rukum West")}


def values_by_unit(data, level, column, value, agg=None, within=None, before_2015=False):
    """Match the place-name column to official names and return ({official name: value}, match table)."""
    import pandas as pd
    if isinstance(data, dict):
        data = pd.Series(data)
    if isinstance(data, pd.Series):
        names, vals = pd.Series(data.index, index=data.index), data
    else:
        names = data[column]
        if value is None:
            raise ValueError("give value= (the column to colour by)")
        vals = data[value]
    vals = _as_numbers(vals)
    hint = data[within] if within is not None and hasattr(data, "columns") else None
    m = match(names, level, district=hint)
    m["v"] = list(vals)
    if before_2015 and level == "district":
        from ._match import key
        extra = []
        for i, row in m[m.how == "no match"].iterrows():
            parts = SPLIT_2015.get(key(row.value))
            if parts:
                m.loc[i, ["name", "how"]] = [parts[0], "split 2015"]
                extra.append({**row.to_dict(), "name": parts[1], "how": "split 2015"})
        if extra:
            import pandas as pd
            m = pd.concat([m, pd.DataFrame(extra)], ignore_index=True)
    amb = m[m.how == "ambiguous"]
    if len(amb):
        warnings.warn(f"{len(amb)} local-unit name(s) exist in several districts and were left off the map, "
                      f"e.g. {amb.value.iloc[0]!r} ({amb.suggestions.iloc[0]}). Pass within='<district column>'.",
                      stacklevel=3)
    bad = m[m.how == "no match"]
    if len(bad):
        lines = [f"  {v!r}" + (f" (did you mean {s}?)" if s else "")
                 for v, s in zip(bad.value, bad.suggestions, strict=True)]
        warnings.warn(f"{len(bad)} name(s) not found as a {level} of Nepal and left off the map:\n" + "\n".join(lines),
                      stacklevel=3)
    ok = m[m.name.notna()]
    dup = ok[ok.name.duplicated(keep=False)]
    if len(dup) and agg is None:
        ex = dup.groupby("name").value.apply(lambda s: " / ".join(map(str, s.unique()[:3]))).head(3)
        raise ValueError(f"{dup.name.nunique()} {level}(s) appear more than once ({'; '.join(ex)}). "
                         "Say how to combine them with agg='sum', 'mean', 'first' ...")
    out = ok.groupby("name").v.agg(agg) if agg else ok.set_index("name").v
    return out.to_dict(), m


def plot(data=None, value=None, *, province=None, district=None, municipality=None, within=None, level=None,
         agg=None, before_2015=False,
         ax=None, cmap=None, center=None, vmin=None, vmax=None, title=None, labels=None, nepali=False,
         legend=True, borders=True, missing="#e5e7eb", edgecolor="#ffffff", figsize=(10, 6.2), fmt=None):
    """Colour a map of Nepal by a column of your data.

    data:   a DataFrame (with a column of place names and a value column), a Series or a dict indexed by
            place names, or None for a blank map.
    value:  the column to colour by. Numbers get a colour scale (diverging around 0 if values go below and
            above 0, or around ``center``); text gets one colour per category.
    province= / district= / municipality=: the column with the place names. Names are matched however they
            are written: "Kavre", "काभ्रे", "Kavrepalanchok District", Preeti, close misspellings. Names
            that do not match are listed in a warning, never guessed silently.
    within: for municipality=, a column of district names, used when a local-unit name exists in several
            districts.
    before_2015: for district data from before 2015 (such as the 2011 census): draw the value of the old
            Nawalparasi district on both Nawalpur and Parasi, and of old Rukum on Rukum East and West.
            Right for rates and percentages; for counts, split the numbers yourself.
    agg:    how to combine rows that name the same place ("sum", "mean", ...). Without it, duplicates raise
            an error instead of being silently overwritten.
    nepali: Nepali place names and digits on the map.

    Returns the matplotlib Axes.
    """
    import matplotlib.pyplot as plt
    from matplotlib import colors as mcolors
    from matplotlib.collections import PolyCollection
    from matplotlib.patches import Patch

    if data is None:
        lv = level_name(level or "district")
        vals: dict = {}
        col_label = None
    else:
        lv, col = _guess(data, province, district, municipality) if level is None else (level_name(level), None)
        if col is None and hasattr(data, "columns"):
            col = {"province": province, "district": district, "municipality": municipality}[lv]
        vals, _ = values_by_unit(data, lv, col, value, agg, within, before_2015)
        col_label = value if value is not None else getattr(data, "name", None)
    recs = units(lv)
    if ax is None:
        _, ax = plt.subplots(figsize=figsize)

    numbers = [v for v in vals.values() if v is not None and not (isinstance(v, float) and math.isnan(v))]
    numeric = bool(numbers) and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in numbers)
    facecolors, handles = {}, []
    norm = sm = None
    if numeric:
        lo = min(numbers) if vmin is None else vmin
        hi = max(numbers) if vmax is None else vmax
        mid = center if center is not None else (0 if lo < 0 < hi else None)
        if mid is not None and lo < mid < hi:
            norm = mcolors.TwoSlopeNorm(vcenter=mid, vmin=lo, vmax=hi)
            cm = plt.get_cmap(cmap or "RdBu_r")
        else:
            norm = mcolors.Normalize(vmin=lo, vmax=hi if hi > lo else lo + 1)
            cm = plt.get_cmap(cmap or "YlGnBu")
        for name, v in vals.items():
            if v is not None and not (isinstance(v, float) and math.isnan(v)):
                facecolors[name] = cm(norm(v))
        sm = plt.cm.ScalarMappable(norm=norm, cmap=cm)
    elif numbers:
        cats = list(dict.fromkeys(str(v) for v in numbers))
        cm = plt.get_cmap(cmap or ("tab10" if len(cats) <= 10 else "tab20"))
        colour = {c: cm(i % cm.N) for i, c in enumerate(cats)}
        for name, v in vals.items():
            if v is not None and not (isinstance(v, float) and math.isnan(v)):
                facecolors[name] = colour[str(v)]
        handles = [Patch(facecolor=colour[c], label=c) for c in cats]

    polys, fcs, hatched = [], [], []
    for u in recs:
        has = u["id"] in facecolors
        for ring in u["rings"]:
            polys.append(ring)
            fcs.append(facecolors[u["id"]] if has else (missing if data is not None else "#dbeafe"))
            if data is not None and not has:
                hatched.append(ring)
    ax.add_collection(PolyCollection(polys, facecolors=fcs, edgecolors=edgecolor,
                                     linewidths=0.6 if lv != "municipality" else 0.25))
    if hatched:
        ax.add_collection(PolyCollection(hatched, facecolors="none", edgecolors="#9ca3af", hatch="////",
                                         linewidths=0))
        handles.append(Patch(facecolor=missing, edgecolor="#9ca3af", hatch="////",
                             label="कुनै डेटा छैन" if nepali else "no data"))
    if borders and lv != "province":
        prov = [r for p in units("province") for r in p["rings"]]
        ax.add_collection(PolyCollection(prov, facecolors="none", edgecolors="#334155", linewidths=1.1))
    if labels is None:
        labels = lv == "province"
    if labels:
        for u in recs:
            if lv == "municipality" and u["id"] not in facecolors:
                continue
            txt = (u.get("name_ne") or u["name"]) if nepali else u["name"]
            fc = facecolors.get(u["id"])
            dark = fc is not None and (0.299 * fc[0] + 0.587 * fc[1] + 0.114 * fc[2]) < 0.5
            ax.text(*u["label"], txt, ha="center", va="center", fontsize=9 if lv == "province" else 6.5,
                    color="#ffffff" if dark else "#0f172a", fontweight="bold" if lv == "province" else "normal")
    ax.set_xlim(79.95, 88.3)
    ax.set_ylim(26.3, 30.5)
    ax.set_aspect(ASPECT)
    ax.set_axis_off()
    if sm is not None and legend:
        cb = ax.figure.colorbar(sm, ax=ax, orientation="horizontal", fraction=0.045, pad=0.02, shrink=0.6)
        if col_label is not None:
            cb.set_label(str(col_label))
        if nepali or fmt:
            from matplotlib.ticker import FuncFormatter

            def tick(x, _):
                s = (fmt or "{:g}").format(x)
                return s.translate(_NE) if nepali else s
            cb.ax.xaxis.set_major_formatter(FuncFormatter(tick))
    if handles and legend:
        ax.legend(handles=handles, loc="upper right", frameon=False, fontsize=9)
    if title:
        ax.set_title(title, loc="left", fontsize=13, fontweight="bold")
    ax.annotate("Boundaries: Survey Department of Nepal via UN OCHA and geoJSON-Nepal", (0.0, 0.0),
                xycoords="axes fraction", fontsize=6.5, color="#64748b")
    return ax


def geojson(level: str = "district") -> dict:
    """The (simplified) outlines of one level as a GeoJSON FeatureCollection, for folium, plotly or geopandas."""
    feats = []
    for u in units(level):
        props = {k: v for k, v in u.items() if k not in ("rings", "label")}
        polys = [[ring] for ring in u["rings"]]
        feats.append({"type": "Feature", "properties": props,
                      "geometry": {"type": "MultiPolygon", "coordinates": polys}})
    return {"type": "FeatureCollection", "features": feats, "source": source()}
