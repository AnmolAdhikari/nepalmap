import warnings

import matplotlib
import pandas as pd
import pytest

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import nepalmap  # noqa: E402


@pytest.fixture(autouse=True)
def _close():
    yield
    plt.close("all")


def test_data_sizes_and_names():
    assert len(nepalmap.table("province")) == 7
    d = nepalmap.table("district")
    assert len(d) == 77 and d.name.is_unique and d.name_ne.is_unique and d.pcode.is_unique
    assert set(d.province) == {"Koshi", "Madhesh", "Bagmati", "Gandaki", "Lumbini", "Karnali", "Sudurpashchim"}
    assert d.groupby("province").size().to_dict() == {"Bagmati": 13, "Gandaki": 11, "Karnali": 10, "Koshi": 14,
                                                      "Lumbini": 12, "Madhesh": 8, "Sudurpashchim": 9}
    assert abs(d.area_km2.sum() - 147516) / 147516 < 0.01          # Nepal's official area
    m = nepalmap.table("municipality")
    assert m.id.is_unique and m.district.isin(d.name).all() and m.protected.sum() == 18


@pytest.mark.parametrize("value, name, how", [
    ("Kavre", "Kavrepalanchok", "alias"), ("Kabhrepalanchok", "Kavrepalanchok", "alias"),
    ("KATHMANDU ", "Kathmandu", "exact"), ("Lalitpur District", "Lalitpur", "exact"),
    ("काठमाडौं", "Kathmandu", "nepali"), ("चितवन जिल्ला", "Chitwan", "nepali"), ("Chitwann", "Chitwan", "close"),
    ("Nawalparasi East", "Nawalpur", "alias"), ("Nawalparasi (West)", "Parasi", "alias"),
    ("Sindhupalchowk", "Sindhupalchok", "alias"), ("Dhanusa", "Dhanusha", "alias"), ("Tanahu", "Tanahun", "alias"),
    ("Grand Total", None, "total"), ("जम्मा", None, "total"), (None, None, "empty"),
    ("Rukum", None, "no match"), ("Mountain", None, "no match"),
])
def test_district_matching(value, name, how):
    m = nepalmap.match_one(value, "district")
    assert (m.name, m.how) == (name, how)


def test_old_rukum_is_not_guessed():
    m = nepalmap.match_one("Rukum", "district")
    assert m.name is None and set(m.suggestions) == {"Rukum East", "Rukum West"}


@pytest.mark.parametrize("value, name", [("Province 1", "Koshi"), ("प्रदेश ३", "Bagmati"), ("3", "Bagmati"),
                                         ("Sudurpaschim", "Sudurpashchim"), ("Madhes", "Madhesh"),
                                         ("Gandaki Province", "Gandaki"), ("कर्णाली", "Karnali")])
def test_province_matching(value, name):
    assert nepalmap.match_one(value, "province").name == name


def test_preeti_names_match():
    pytest.importorskip("shuddha")
    assert nepalmap.match_one("sf7df8f}+", "district").name == "Kathmandu"


def test_local_units_with_repeated_names():
    t = nepalmap.match(["Bagmati", "Bagmati", "Pokhara", "Pokhara Lekhnath", "Pokhara"], "municipality",
                       district=["Sarlahi", None, "Kaski", None, "Parsa"])
    assert t.name.tolist()[:4] == ["Bagmati (Sarlahi)", None, "Pokhara", "Pokhara"] or \
        (t.name.iloc[0] == "Bagmati (Sarlahi)" and pd.isna(t.name.iloc[1]) and t.name.iloc[2] == "Pokhara")
    assert t.how.tolist() == ["exact", "ambiguous", "exact", "alias", "other district"]


def test_standardize():
    out = nepalmap.standardize(pd.DataFrame({"d": ["Kavre", "चितवन", "Grand Total"], "x": [1, 2, 3]}), district="d")
    assert out.district.tolist()[:2] == ["Kavrepalanchok", "Chitwan"]
    assert out.district_ne.tolist()[:2] == ["काभ्रेपलाञ्चोक", "चितवन"]
    assert out.province.tolist()[:2] == ["Bagmati", "Bagmati"]
    assert out.district_match.tolist() == ["alias", "nepali", "total"]


def _districts(values):
    return pd.DataFrame({"District": nepalmap.table("district").name, "v": values})


def test_plot_numbers_and_unmatched_warning():
    df = _districts(range(77))
    df.loc[0, "District"] = "Nowhere"
    with pytest.warns(UserWarning, match="Nowhere"):
        ax = nepalmap.plot(df, district="District", value="v", title="t")
    assert ax.get_title(loc="left") == "t" and len(ax.collections) == 3      # units, "no data" hatch, provinces


def test_plot_duplicates_need_agg():
    df = pd.concat([_districts([1.0] * 77), _districts([2.0] * 77)])
    with pytest.raises(ValueError, match="agg="):
        nepalmap.plot(df, district="District", value="v")
    vals, _ = nepalmap.values_by_unit(df, "district", "District", "v", agg="sum")
    assert vals["Kathmandu"] == 3.0


def test_plot_diverging_categories_nepali_and_blank():
    ax = nepalmap.plot({"Koshi": -2, "Madhesh": 3, "Bagmati": 1}, level="province", nepali=True)
    assert any(t.get_text() == "कोशी" for t in ax.texts)
    nepalmap.plot(_districts(["a", "b"] * 38 + ["a"]), district="District", value="v")
    nepalmap.plot(level="municipality")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        nepalmap.plot(pd.DataFrame({"Province": ["Province 1", "प्रदेश २"], "y": [1, 2]}), value="y")


def test_geojson():
    g = nepalmap.geojson("province")
    assert g["type"] == "FeatureCollection" and len(g["features"]) == 7
    ring = g["features"][0]["geometry"]["coordinates"][0][0]
    assert all(79.9 < x < 88.3 and 26.3 < y < 30.5 for x, y in ring)


def test_census_2011_districts_before_2015():
    df = pd.DataFrame({"District": ["Nawalparasi ", "Rukum ", "Kathmandu", "Grand Total"],
                       "poverty": ["8.90%", 47, 7.6, 25]})
    with pytest.warns(UserWarning):
        vals, m = nepalmap.values_by_unit(df, "district", "District", "poverty", before_2015=True)
    assert vals == {"Nawalpur": 8.9, "Parasi": 8.9, "Rukum East": 47, "Rukum West": 47, "Kathmandu": 7.6}
    with pytest.warns(UserWarning, match="Rukum"):
        vals, _ = nepalmap.values_by_unit(df, "district", "District", "poverty")
    assert "Rukum West" not in vals
