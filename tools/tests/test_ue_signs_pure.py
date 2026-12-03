"""J-56, J-56b: golmok/signs_pure.py - fictional shop signs for the WP-22 alley zone (WP-26 pure rules).

Which building gets a shop and of what kind (usage / category, the use compared without spaces), the
same sign for the same (seed, building id), names only from the module's word lists (each word with its
own sub-lines, no famous name), the real-name blocklist hook (ships empty), the last names of a kind
(every name is reachable), and the real zone file (unreal/Golmok/Config/Golmok/zone_alley_yeonnam.json,
read only): one sign per neighbourhood-facility building, no name twice, and a snapshot of its signs so a
change of the hash recipe or a word list is deliberate. Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import sys
import unicodedata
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
    assert (
        sp.shop_pool("제1종 근린생활시설") == sp.POOL_1 and sp.shop_pool(" 제2종 근린생활 시설 ") == sp.POOL_2
    )
    assert sp.shop_pool(unicodedata.normalize("NFD", "제1종근린생활시설")) == sp.POOL_1
    assert sp.shop_pool("근린생활시설") == sp.POOL_2  # no 1종/2종: the eating-and-services pool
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
        words = dict(sp.KINDS[s["kind"]])
        prefix, word = s["name"].split(" ")
        assert prefix in sp.PREFIXES and word in words, s
        assert s["sub"] == "" or s["sub"] in words[word], s  # the word's own sub-lines
        assert 0 < len(s["name"]) <= 10, s
    assert set(sp.KINDS) == set(sp.POOL_ANY)


def test_the_blocklist_hook():
    assert sp.REAL_NAME_BLOCKLIST == frozenset()  # filled only from a verified list (WP-26)
    s = sp.shop_sign("1983193396084509391300000000", "제2종근린생활시설")
    spaceless = {s["name"].replace(" ", "")}
    other = sp.shop_sign("1983193396084509391300000000", "제2종근린생활시설", avoid=spaceless)
    assert other["name"] != s["name"] and other["kind"] == s["kind"]
    every = set(sp.kind_names(s["kind"]))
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


def _digest(signs):
    return hashlib.sha256(json.dumps(signs, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def test_the_real_zone_snapshot():
    signs = sp.zone_signs(_fronting())
    assert signs[:3] == [
        {
            "building_id": "1968193297754509780100000000",
            "kind": "studio",
            "name": "파란 화실",
            "sub": "취미 미술",
        },
        {"building_id": "1968193305664509773900000000", "kind": "restaurant", "name": "언덕 국수", "sub": ""},
        {"building_id": "1971193254004509604100000000", "kind": "restaurant", "name": "둥근 국수", "sub": ""},
    ]
    assert [_digest(sp.zone_signs(_fronting(), seed=k)) for k in range(3)] == [
        "8bb4646ff2b2383b404a2e55a86e819f22f1d66e1b5741caca2857328609dc88",
        "22c8a4bf0e24d48a3cba70540d59e290e4e0236c60eb31de3101e4e802028ae0",
        "368ff17441c5d3834787322e7ccd2ec7ed80cf5630d311a054ae0a987b1ec39b",
    ]


def test_input_edges_and_the_last_names():
    for bad in ("골목 커피", ""):
        with pytest.raises(TypeError, match="not a str"):
            sp.shop_sign("1983193396084509391300000000", "제2종근린생활시설", avoid=bad)
        with pytest.raises(TypeError, match="not a str"):
            sp.zone_signs(_fronting(), avoid=bad)
    names = sp.kind_names("shop")
    assert len(names) == len(sp.PREFIXES) * len(sp.KINDS["shop"]) == 72
    sales = [{"id": f"s{k:03d}", "usage": "판매시설"} for k in range(len(names))]
    signs = sp.zone_signs(sales)
    assert sorted(s["name"] for s in signs) == sorted(names)  # every name reachable, none twice
    with pytest.raises(ValueError, match="all 72 names taken"):
        sp.zone_signs([*sales, {"id": "s999", "usage": "판매시설"}])
    for name in names:  # the one free name is found, whatever the hashed tries hit
        last = sp.shop_sign("s000", "판매시설", avoid=set(names) - {name})
        assert last["name"] == name and last["kind"] == "shop"


def test_the_word_lists_fit_and_weigh():
    assert sp.FAMOUS_NAMES == frozenset({"골목식당"}) and "골목 식당" not in sp.kind_names("restaurant")
    rid = next(
        f"r{k}" for k in range(500) if sp.shop_sign(f"r{k}", "제2종근린생활시설")["kind"] == "restaurant"
    )
    almost = set(sp.kind_names("restaurant"))
    with pytest.raises(ValueError, match="no free sign name"):
        sp.shop_sign(rid, "제2종근린생활시설", avoid=almost)  # 골목 식당 is not in avoid and still never made
    studio = dict(sp.KINDS["studio"])
    assert "증명사진" in studio["사진관"] and "증명사진" not in studio["화실"] + studio["공방"]
    for kind, words in sp.KINDS.items():
        assert len({w for w, _ in words}) == len(words) and all(subs for _, subs in words), kind
    assert set(sp.KIND_WEIGHTS) == set(sp.KINDS) and min(sp.KIND_WEIGHTS.values()) >= 1
    seen = {}
    for seed in range(100):
        for s in sp.zone_signs(_fronting(), seed=seed):
            seen[s["kind"]] = seen.get(s["kind"], 0) + 1
    assert seen["cafe"] + seen["restaurant"] > 2 * (seen["studio"] + seen["academy"])
