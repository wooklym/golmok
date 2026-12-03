"""J-56: golmok/signs_pure.py - fictional shop signs for the WP-22 alley zone (the pure rules of WP-26).

Which building gets a shop and of what kind (usage / category), the same sign for the same (seed,
building id), names only from the module's word lists, the real-name blocklist hook (ships empty), and
the real zone file (unreal/Golmok/Config/Golmok/zone_alley_yeonnam.json, read only): one sign per
neighbourhood-facility building, no name twice. Standard library only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ZONE_JSON = ROOT / "unreal" / "Golmok" / "Config" / "Golmok" / "zone_alley_yeonnam.json"
sys.path.insert(0, str(ROOT / "unreal" / "Golmok" / "Content" / "Python"))
from golmok import signs_pure as sp  # noqa: E402


def _fronting():
    return json.loads(ZONE_JSON.read_text(encoding="utf-8"))["golmok"]["fronting_buildings"]


def test_which_buildings_get_a_shop():
    assert sp.shop_pool("제1종근린생활시설") == sp.POOL_1
    assert sp.shop_pool("제2종근린생활시설") == sp.POOL_2
    assert sp.shop_pool("판매시설") == sp.POOL_SALES
    assert sp.shop_pool(None, 2) == sp.POOL_ANY and sp.shop_pool("", 2) == sp.POOL_ANY
    for usage, category in (("단독주택", 1), ("공동주택", 1), ("업무시설", 3), (None, 0), (None, None)):
        assert sp.shop_pool(usage, category) == ()
        assert sp.shop_sign("1990193276644509789000000000", usage, category) is None
    assert set(sp.POOL_ANY) == set(sp.POOL_1) | set(sp.POOL_2)


def test_same_building_same_sign_and_the_seed_changes_it():
    a = sp.shop_sign("1991193286464509640600000000", "제2종근린생활시설", 2)
    assert a == sp.shop_sign("1991193286464509640600000000", "제2종근린생활시설", 2)
    assert a["building_id"] == "1991193286464509640600000000" and a["kind"] in sp.POOL_2
    zone0 = sp.zone_signs(_fronting())
    zone1 = sp.zone_signs(_fronting(), seed=1)
    assert [s["building_id"] for s in zone0] == [s["building_id"] for s in zone1]
    assert sum(x["name"] != y["name"] for x, y in zip(zone0, zone1, strict=True)) >= len(zone0) // 2


def test_names_come_only_from_the_word_lists():
    for k in range(200):
        s = sp.shop_sign(f"b{k}", "", 2, seed=k)
        words, subs = sp.KINDS[s["kind"]]
        prefix, word = s["name"].split(" ")
        assert prefix in sp.PREFIXES and word in words, s
        assert s["sub"] == "" or s["sub"] in subs, s
        assert 0 < len(s["name"]) <= 10, s
    assert set(sp.KINDS) == set(sp.POOL_ANY)


def test_the_blocklist_hook():
    assert sp.REAL_NAME_BLOCKLIST == frozenset()  # filled only from a verified list (WP-26)
    s = sp.shop_sign("1983193396084509391300000000", "제2종근린생활시설")
    spaceless = {s["name"].replace(" ", "")}
    other = sp.shop_sign("1983193396084509391300000000", "제2종근린생활시설", avoid=spaceless)
    assert other["name"] != s["name"] and other["kind"] == s["kind"]
    every = {f"{p} {w}" for p in sp.PREFIXES for w in sp.KINDS[s["kind"]][0]}
    with pytest.raises(ValueError, match="no free sign name"):
        sp.shop_sign("1983193396084509391300000000", "제2종근린생활시설", avoid=every)


def test_the_real_zone():
    fronting = _fronting()
    shops = [b for b in fronting if "근린생활" in (b.get("usage") or "")]
    assert len(fronting) == 39 and len(shops) == 21
    signs = sp.zone_signs(fronting)
    assert [s["building_id"] for s in signs] == sorted(b["id"] for b in shops)
    names = [sp.normalize_name(s["name"]) for s in signs]
    assert len(set(names)) == len(names)
    assert signs == sp.zone_signs(list(reversed(fronting)))
    assert {s["kind"] for s in signs} <= set(sp.POOL_1) | set(sp.POOL_2)
    assert 0 < sum(s["sub"] == "" for s in signs) < len(signs)
    taken = sp.zone_signs(fronting, avoid={signs[0]["name"]})
    assert taken[0]["name"] != signs[0]["name"] and signs[0]["name"] not in {s["name"] for s in taken}
    many = sp.zone_signs([{"id": f"x{k:03d}", "usage": "제1종근린생활시설"} for k in range(120)])
    assert len({sp.normalize_name(s["name"]) for s in many}) == 120
