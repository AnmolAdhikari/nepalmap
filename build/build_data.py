"""Build nepalmap's compact boundary file from geoJSON-Nepal (MIT; derived from UN OCHA Nepal COD-AB, Survey
Department of Nepal). Run once; the output ships in the package. Needs shapely (build time only)."""
import gzip
import json
import sys

from shapely.geometry import shape

sys.path.insert(0, "/home/claude/nepalmap/build")
from names import DISTRICTS, LEVELS, PROVINCES

SRC = "/tmp/gjn"
OUT = "/home/claude/nepalmap/src/nepalmap/data/nepal.json.gz"


def rings(geom, tol, min_area):
    geom = geom.simplify(tol, preserve_topology=True)
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    out = []
    for p in polys:
        if p.area < min_area:
            continue
        out.append([[round(x, 4), round(y, 4)] for x, y in p.exterior.coords])
    return out


def label(geom):
    p = geom.representative_point()
    return [round(p.x, 4), round(p.y, 4)]


data = {"provinces": [], "districts": [], "municipalities": []}
RENAMED = {"Pokhara Lekhnath": "Pokhara"}       # renamed after the boundary data was made
dist_geo = {}
d = json.load(open(f"{SRC}/nepal-districts-new.geojson"))
for f in d["features"]:
    pr = f["properties"]; g = shape(f["geometry"]).buffer(0)
    key = pr["DIST_EN"]; en, ne, al = DISTRICTS[key]
    pen, pne, _ = PROVINCES[pr["ADM1_EN"]]
    dist_geo[en] = (g, pen)
    data["districts"].append({"name": en, "name_ne": ne, "aliases": sorted(set(al + [key]) - {en}),
                              "province": pen, "pcode": pr["DIST_PCODE"], "label": label(g),
                              "area_km2": None, "rings": rings(g, 0.004, 1e-5)})
s = json.load(open(f"{SRC}/nepal-states.geojson"))
for f in s["features"]:
    pr = f["properties"]; g = shape(f["geometry"]).buffer(0)
    en, ne, al = PROVINCES[pr["ADM1_EN"]]
    data["provinces"].append({"name": en, "name_ne": ne, "aliases": al, "number": int(pr["ADM1_EN"]),
                              "pcode": pr["ADM1_PCODE"], "label": label(g), "rings": rings(g, 0.006, 1e-5)})
m = json.load(open(f"{SRC}/nepal-municipalities.geojson"))
for f in m["features"]:
    pr = f["properties"]
    if not pr.get("NAME"):          # one unnamed sliver in the source data
        continue
    g = shape(f["geometry"]).buffer(0)
    if g.is_empty:
        continue
    pt = g.representative_point()
    best = max(dist_geo.items(), key=lambda kv: kv[1][0].intersection(g).area if kv[1][0].intersects(g) else -1)
    district, province = best[0], best[1][1]
    protected = LEVELS.get((pr.get("LEVEL") or "").strip()) == "Protected area"
    nm = pr["NAME"].strip()
    data["municipalities"].append({"name": RENAMED.get(nm, nm), "aliases": [nm] if nm in RENAMED else [], "district": district, "province": province,
                                   "protected": protected, "label": label(g), "rings": rings(g, 0.0015, 2e-6)})
# the source splits a few units into several features: merge them
merged = {}
for r in data["municipalities"]:
    k = (r["name"], r["district"])
    if k in merged:
        merged[k]["rings"] += r["rings"]
    else:
        merged[k] = r
data["municipalities"] = list(merged.values())
# areas from the unsimplified shapes, in km2 (equal-area approximation at Nepal's latitude)
import math

for rec in data["districts"]:
    g = dist_geo[rec["name"]][0]
    rec["area_km2"] = round(g.area * 111.32 ** 2 * math.cos(math.radians(28.2)))
data["source"] = ("Boundaries: geoJSON-Nepal by Saugat Acharya (MIT), derived from UN OCHA Nepal administrative "
                  "boundaries (COD-AB), Survey Department of Nepal. Simplified for plotting.")
raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
with gzip.open(OUT, "wt", encoding="utf-8", compresslevel=9) as fh:
    fh.write(raw)
import os

print({k: len(v) for k, v in data.items() if isinstance(v, list)}, os.path.getsize(OUT) // 1024, "KB")
print(sum(r["protected"] for r in data["municipalities"]), "protected areas")
from collections import Counter

print(Counter(r["district"] for r in data["municipalities"]).most_common(3), len(set(r["district"] for r in data["municipalities"])))
