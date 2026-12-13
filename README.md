# nepalmap

**Maps of Nepal from your data in one line.** Provinces, all 77 districts and local units (palikas), with place
names matched however they are written.

[![PyPI](https://img.shields.io/pypi/v/nepalmap)](https://pypi.org/project/nepalmap/)
[![CI](https://github.com/AnmolAdhikari/nepalmap/actions/workflows/ci.yml/badge.svg)](https://github.com/AnmolAdhikari/nepalmap/actions)
[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AnmolAdhikari/nepalmap/blob/main/examples/quickstart.ipynb)

```bash
pip install nepalmap
```

```python
import nepalmap
nepalmap.plot(df, district="District", value="poverty")
```

![Poverty and literacy by district, census 2011](https://raw.githubusercontent.com/AnmolAdhikari/nepalmap/main/docs/census.png)

## The story

A journalist has the 2011 census table of Nepal's districts and wants a map of poverty for tomorrow's article.
Making it usually takes a day: find a boundary file, install a GIS stack, and then discover that the data says
`"Kavre"` and the map says `"Kabhrepalanchok"`, that every name ends in a space, that the poverty column is
text because some cells say `"64.10%"`, and that the census still has **Nawalparasi** and **Rukum**, two
districts that were split in 2015. A careless join colours them wrong, or silently leaves them blank.

nepalmap does it in one line, and it tells you about every one of those problems instead of hiding them:

```
UserWarning: 'Percentage of population in poverty' holds numbers stored as text (e.g. '47.2'); read as numbers
UserWarning: 2 name(s) not found as a district of Nepal and left off the map:
  'Nawalparasi ' (did you mean Parasi, Nawalpur?)
  'Rukum ' (did you mean Rukum West, Rukum East?)
```

Pass `before_2015=True` and the old district's value is drawn on both halves (right for rates and
percentages; for counts, split the numbers yourself).

## Names, however they are written

```python
>>> nepalmap.match(["Kavre", "काठमाडौं", "Lalitpur District", "Chitwann", "Grand Total", "Rukum"])
               value            name      how  score              suggestions
0              Kavre  Kavrepalanchok    alias  1.000
1           काठमाडौं       Kathmandu   nepali  1.000
2  Lalitpur District        Lalitpur    exact  1.000
3           Chitwann         Chitwan    close  0.933
4        Grand Total             NaN    total  0.000
5              Rukum             NaN no match  0.000  Rukum West, Rukum East
```

- English spellings, alternative spellings (Kavre, Kabhre, Sindhupalchowk, Dhanusa, Tanahu, Nawalparasi East...),
  Nepali names (काठमाडौं), Preeti font text and close misspellings, each with **how** it was matched.
- Totals rows ("Total", "Grand Total", "जम्मा", "Nepal") are recognised and left out, never drawn as a district.
- Ambiguous names are never guessed: old "Rukum" is now two districts, and 32 local-unit names (such as
  "Bagmati") exist in more than one district. Pass `within="District"` to settle those.
- Two rows for the same district raise an error unless you say how to combine them (`agg="sum"`), so nothing is
  silently overwritten.

`nepalmap.standardize(df, district="District")` adds the official English and Nepali names and the province, so
any two Nepal tables join cleanly.

## What it draws

| | |
|---|---|
| `nepalmap.plot(df, province="Province", value="x")` | 7 provinces ("Province 1", "प्रदेश ३" and "Koshi" all work) |
| `nepalmap.plot(df, district="District", value="x")` | 77 districts, with province borders |
| `nepalmap.plot(df, municipality="Palika", within="District", value="x")` | local units |
| `nepalmap.plot(level="district")` | a blank map |
| `value=` numbers | a colour scale; diverging around 0 when values go below and above 0 (or `center=`) |
| `value=` text | one colour per category |
| `nepali=True` | Nepali place names and digits (२०, ४०, ६०) |
| `nepalmap.geojson("district")` | the outlines as GeoJSON, for folium, plotly or geopandas |
| `nepalmap.table("district")` | names in English and Nepali, province, official code, area |

Places with no data are hatched and listed as "no data", so a gap is never mistaken for a low value. It needs
only pandas and matplotlib: no GIS libraries, no internet, no API key.

## Data

Outlines are simplified from [geoJSON-Nepal](https://github.com/mesaugat/geoJSON-Nepal) (MIT), derived from the
UN OCHA administrative boundaries based on Survey Department of Nepal data. Local units follow the 2017
boundary data (742 local units and 18 protected areas; Nepal has 753 local levels today). See
[NOTICE.md](NOTICE.md).

## Part of *Statistics That Lie*

A free series of Python tools that catch numbers which are true but misleading, by
[Anmol Adhikari](https://github.com/AnmolAdhikari). nepalmap goes well with
[shuddha](https://github.com/AnmolAdhikari/shuddha) (clean Nepali text) and
[dataglance](https://github.com/AnmolAdhikari/dataglance) (find the totals row before it becomes a district).

MIT licence.
