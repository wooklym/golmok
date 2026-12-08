"""QA19: the street's extra sounds, the pure part (no unreal).

Config/Golmok/soundscape.json names the recordings (with where each came from), the layers that play over the
whole street in some lighting presets, and the kinds of sound spot.  golmok.soundscape imports the recordings
and puts the spots in the level; UGolmokSoundscapeSubsystem and AGolmokSoundSpot play them.
"""

import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
CONFIG = os.path.join(PROJECT, "Config", "Golmok", "soundscape.json")
ROOT = os.path.join(PROJECT, "Content", "Golmok", "Soundscape")
WHERE = ("both", "outdoor", "interior")
ASSET_KEYS = (
    "source",
    "asset",
    "title",
    "author",
    "license",
    "license_url",
    "source_url",
    "changes",
    "verified",
)
CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/"


def _number(value, low, high, name):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name}: expected number in [{low}, {high}]")


def _presets(value, name, allow_empty):
    if (
        not isinstance(value, list)
        or any(not isinstance(p, str) or not p for p in value)
        or (not value and not allow_empty)
    ):
        raise ValueError(f"{name}: expected list of preset names")


def validate(data):
    """Raises ValueError with the path of the first thing that is wrong.  Returns data."""
    if not isinstance(data, dict) or set(data) != {"schema_version", "assets", "layers", "spots"}:
        raise ValueError("soundscape: expected schema_version, assets, layers, spots")
    if data["schema_version"] != 1:
        raise ValueError("schema_version: expected 1")
    assets = data["assets"]
    if not isinstance(assets, dict) or not assets:
        raise ValueError("assets: expected object")
    seen = set()
    for key, item in assets.items():
        name = f"assets.{key}"
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", key):
            raise ValueError(f"{name}: expected lowercase asset id")
        if not isinstance(item, dict) or set(item) != set(ASSET_KEYS):
            raise ValueError(f"{name}: expected {', '.join(ASSET_KEYS)}")
        for field in ASSET_KEYS:
            if not isinstance(item[field], str) or not item[field].strip():
                raise ValueError(f"{name}.{field}: expected text")
        if item["source"] != f"src/{key}.wav":
            raise ValueError(f"{name}.source: expected src/{key}.wav")
        if item["asset"] != f"/Game/Golmok/Soundscape/SW_{key}.SW_{key}":
            raise ValueError(f"{name}.asset: expected /Game/Golmok/Soundscape/SW_{key}.SW_{key}")
        if item["license"] != "CC0-1.0" or item["license_url"] != CC0_URL:
            raise ValueError(f"{name}.license: expected CC0-1.0 with its URL")
        if not item["source_url"].startswith("https://"):
            raise ValueError(f"{name}.source_url: expected HTTPS URL")
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", item["verified"]):
            raise ValueError(f"{name}.verified: expected YYYY-MM-DD")
        if item["source_url"] in seen:
            raise ValueError(f"{name}.source_url: used twice")
        seen.add(item["source_url"])
    layers = data["layers"]
    if not isinstance(layers, list):
        raise ValueError("layers: expected list")
    ids = set()
    for k, layer in enumerate(layers):
        name = f"layers[{k}]"
        if not isinstance(layer, dict) or set(layer) != {
            "id",
            "asset",
            "presets",
            "gain",
            "fade_seconds",
            "interior_gain",
        }:
            raise ValueError(f"{name}: expected id, asset, presets, gain, fade_seconds, interior_gain")
        if not isinstance(layer["id"], str) or not layer["id"] or layer["id"] in ids:
            raise ValueError(f"{name}.id: expected unique text")
        ids.add(layer["id"])
        if layer["asset"] not in assets:
            raise ValueError(f"{name}.asset: expected asset id")
        _presets(layer["presets"], f"{name}.presets", allow_empty=False)
        _number(layer["gain"], 0, 2, f"{name}.gain")
        _number(layer["fade_seconds"], 0, 30, f"{name}.fade_seconds")
        _number(layer["interior_gain"], 0, 1, f"{name}.interior_gain")
    spots = data["spots"]
    if not isinstance(spots, dict):
        raise ValueError("spots: expected object")
    for kind, spot in spots.items():
        name = f"spots.{kind}"
        if not isinstance(spot, dict) or set(spot) != {
            "asset",
            "gain",
            "inner_cm",
            "outer_cm",
            "where",
            "presets",
            "max",
        }:
            raise ValueError(f"{name}: expected asset, gain, inner_cm, outer_cm, where, presets, max")
        if spot["asset"] not in assets:
            raise ValueError(f"{name}.asset: expected asset id")
        _number(spot["gain"], 0, 2, f"{name}.gain")
        _number(spot["inner_cm"], 0, 5000, f"{name}.inner_cm")
        _number(spot["outer_cm"], 1, 10000, f"{name}.outer_cm")
        if spot["outer_cm"] <= spot["inner_cm"]:
            raise ValueError(f"{name}.outer_cm: expected more than inner_cm")
        if spot["where"] not in WHERE:
            raise ValueError(f"{name}.where: expected both, outdoor or interior")
        _presets(spot["presets"], f"{name}.presets", allow_empty=True)
        if type(spot["max"]) is not int or not 1 <= spot["max"] <= 16:
            raise ValueError(f"{name}.max: expected integer in [1, 16]")
    return data


def load(path=CONFIG):
    with open(path, encoding="utf-8") as f:
        return validate(json.load(f))


def attribution(data):
    """The text of Content/Golmok/Soundscape/ATTRIBUTION.md."""
    lines = [
        "# Soundscape recordings",
        "",
        "Every file is CC0 1.0 (public domain dedication). Listed by asset id.",
        "",
    ]
    for key in sorted(data["assets"]):
        item = data["assets"][key]
        lines += [
            f"## {key}",
            f"- Title: {item['title']}",
            f"- Author: {item['author']}",
            f"- License: {item['license']} ({item['license_url']})",
            f"- Source: {item['source_url']}",
            f"- Changes: {item['changes']}",
            f"- Verified: {item['verified']}",
            "",
        ]
    return "\n".join(lines)


def _spread(items, count):
    """count items spread evenly over the list (all of them when there are fewer)."""
    if len(items) <= count:
        return list(items)
    return [items[(2 * k + 1) * len(items) // (2 * count)] for k in range(count)]


def plan(data, actors):
    """Pure.  Where the sound spots go, from the labels of the level's actors: (kind, x, y, z) for the fridge,
    air conditioners on the walls, shop window rooms with clocks, and some of the shop signs.
    actors: iterable of (label, x, y, z)."""
    spots = data["spots"]
    found = {"fridge": [], "aircon": [], "clock": [], "neon": []}
    room_clocks = []
    rooms = set()
    for label, x, y, z in sorted(actors):
        if label == "Shop_Fridge":
            found["fridge"].append((x, y, z))
        elif label == "Shop_WallClock":
            found["clock"].append((x, y, z))  # the shop's wall clock, kept first
        elif label.startswith(("Prop_AC_", "Prop_ACUnit_")):
            found["aircon"].append((x, y, z))
        elif re.fullmatch(r"Sign_[0-9]+", label):
            found["neon"].append((x, y, z))
        else:
            m = re.fullmatch(r"Room_([0-9]+)_(radio|gifts)_[0-9]+", label)
            if m and m.group(1) not in rooms:  # one spot a room
                rooms.add(m.group(1))
                room_clocks.append((x, y, z + 20.0))
    if "clock" in spots and found["clock"]:
        # the shop's wall clock keeps its spot; the display rooms spread over the rest
        found["clock"] += _spread(room_clocks, max(spots["clock"]["max"] - 1, 0))
    else:
        found["clock"] = room_clocks
    out = []
    for kind in ("fridge", "aircon", "clock", "neon"):
        if kind in spots:
            out += [(kind, x, y, z) for x, y, z in _spread(found[kind], spots[kind]["max"])]
    return out
