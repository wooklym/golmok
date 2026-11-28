"""Locomotion metrics for V-08b / V-15 (pc-verify-v08b.md section 9-2), first slice (J-24, J-24b).

Pure numpy functions over the tick JSON ``golmok-locomotion-ticks/1`` (section 9-1) and a ``report`` CLI:
``python -m golmok_tools.locomotion_metrics report <ticks.json>... [--markdown]``.

- ``planted_travel_cm`` / ``planted_slip_cm_per_m`` mirror ``PlantedTravelCm`` / ``PlantedSlipCmPerM`` in
  ``unreal/Golmok/Source/Golmok/Animation/GolmokLocomotionMath.h`` (non-finite rules included). Per foot
  bone the floor is its lowest finite z over capsule-on-ground ticks; a tick is planted when the capsule is
  on the ground and z <= floor + 2.5 cm; the horizontal step between two consecutive planted ticks counts.
  The slip is the planted travel of ``foot_l`` + ``foot_r`` per metre of capsule horizontal path, and 0
  when the capsule moved less than 1 cm.
- ``slip_frames``: tick pairs in which a planted foot (same rule) moves faster than 15 cm/s horizontally.
- ``legacy_v11_slip``: the V-11 section 14-5 rule. Per socket (``foot_l``, ``foot_r``, ``ball_l``,
  ``ball_r``) the baseline is the 2nd percentile (numpy ``method="linear"``) of its z over on-ground ticks;
  at each tick from the second on, the sockets planted on that tick alone (on ground, z <= baseline +
  2.5 cm) give their horizontal step from the previous tick, the smallest step is summed, and the sum is
  divided by the capsule path in metres (0 below 1 cm).
- Table B: ``reaction_time_s`` (first press of a key on tick k to the first tick j >= k whose horizontal
  ``vel`` (x and y) is >= 0.9 x target, so 0 when the press tick already has it) and ``stop_after_release``
  (first release r after that press to the first tick j >= r below 1 cm/s: seconds and capsule horizontal
  path between those two ticks). No interpolation between ticks.
- Offset Root Bone: ``offset_root_distance_cm`` (|root XY - capsule XY|) and ``offset_yaw_deg``
  (root yaw - (capsule yaw + mesh yaw), mesh yaw -90, wrapped to [-180, 180)).

The ``report`` row prints ``-`` for a value without data: no key press or no hit (table B), no
``root_yaw`` (yaw column), capsule path below 1 cm (both slip columns), no tick pair with both ticks
planted for a foot (``planted_slip_cm_per_m``) and no tick with a planted socket (``legacy_v11_slip``).
A file that cannot be read exits 2 with one ``locomotion_metrics: error:`` line, like a format error.

The meaning of these numbers and any "good" threshold are not decided here.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SCHEMA = "golmok-locomotion-ticks/1"
PLANTED_TOLERANCE_CM = 2.5
MIN_CAPSULE_TRAVEL_CM = 1.0
SLIP_SPEED_CM_S = 15.0
LEGACY_PERCENTILE = 2.0
REACTION_FRACTION = 0.9
STOP_SPEED_CM_S = 1.0
MESH_YAW_DEG = -90.0
FOOT_BONES = ("foot_l", "foot_r")
LEGACY_SOCKETS = ("foot_l", "foot_r", "ball_l", "ball_r")
REQUIRED_BONES = ("root", "foot_l", "foot_r", "ball_l", "ball_r")
SCENE_STRINGS = ("scene", "condition", "pawn_class", "profile", "map")
REPORT_KEY = "W"
REPORT_SPEED = "walk"
COLUMNS = (
    "scene",
    "condition",
    "ticks",
    "capsule_m",
    "planted_slip_cm_per_m",
    "slip_frames",
    "legacy_v11_slip_cm_per_m",
    "walk_react_s",
    "walk_stop_s",
    "walk_stop_cm",
    "offset_max_cm",
    "offset_p95_cm",
    "offset_yaw_max_deg",
)


class TicksError(ValueError):
    """A tick file that does not follow golmok-locomotion-ticks/1."""


@dataclass(frozen=True)
class Scene:
    name: str
    condition: str
    pawn_class: str
    profile: str
    map: str
    speeds: dict[str, float]
    t: np.ndarray
    dt: np.ndarray
    keys: tuple[frozenset[str], ...]
    capsule: np.ndarray
    yaw: np.ndarray
    half_height: np.ndarray
    on_ground: np.ndarray
    vel: np.ndarray
    bones: dict[str, np.ndarray]
    root_yaw: np.ndarray | None


# ---- loader ------------------------------------------------------------------------------------------------


def _need(obj: dict, key: str, where: str, fail):
    if key not in obj:
        fail(f"missing field {where}")
    return obj[key]


def _num(value, where: str, fail) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        fail(f"{where} must be a number")
    try:
        number = float(value)
    except OverflowError:
        fail(f"non-finite value in {where}")
    if not math.isfinite(number):
        fail(f"non-finite value in {where}")
    return number


def _vec3(value, where: str, fail) -> list[float]:
    if not isinstance(value, list) or len(value) != 3:
        fail(f"{where} must be a list of 3 numbers")
    return [_num(v, f"{where}[{k}]", fail) for k, v in enumerate(value)]


def load_ticks(path: str | Path) -> Scene:
    path = Path(path)

    def fail(message: str):
        raise TicksError(f"{path.name}: {message}")

    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        fail(f"not valid UTF-8 (byte {exc.start})")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        fail(f"not valid JSON (line {exc.lineno})")
    except ValueError:
        fail("not valid JSON (number too long)")
    if not isinstance(data, dict):
        fail("top level is not an object")
    schema = _need(data, "schema", "schema", fail)
    if schema != SCHEMA:
        fail(f"schema is {schema!r}, expected {SCHEMA!r}")
    strings = {}
    for key in SCENE_STRINGS:
        value = _need(data, key, key, fail)
        if not isinstance(value, str):
            fail(f"{key} must be a string")
        strings[key] = value
    speeds = _need(data, "speeds", "speeds", fail)
    if not isinstance(speeds, dict):
        fail("speeds must be an object")
    speed_values = {
        k: _num(_need(speeds, k, f"speeds.{k}", fail), f"speeds.{k}", fail) for k in ("walk", "run")
    }
    ticks = _need(data, "ticks", "ticks", fail)
    if not isinstance(ticks, list):
        fail("ticks must be a list")
    if len(ticks) < 2:
        fail(f"scene has {len(ticks)} tick(s), need at least 2")
    has_root_yaw = isinstance(ticks[0], dict) and "root_yaw" in ticks[0]
    t, dt, keys, capsule, yaw, half, ground, vel, root_yaw = [], [], [], [], [], [], [], [], []
    bones: dict[str, list] = {b: [] for b in REQUIRED_BONES}
    for i, tick in enumerate(ticks):
        w = f"ticks[{i}]"
        if not isinstance(tick, dict):
            fail(f"{w} must be an object")
        t.append(_num(_need(tick, "t", f"{w}.t", fail), f"{w}.t", fail))
        if i > 0 and t[i] <= t[i - 1]:
            fail(f"{w}.t is not after ticks[{i - 1}].t")
        dt.append(_num(_need(tick, "dt", f"{w}.dt", fail), f"{w}.dt", fail))
        k = _need(tick, "keys", f"{w}.keys", fail)
        if not isinstance(k, list) or not all(isinstance(s, str) for s in k):
            fail(f"{w}.keys must be a list of strings")
        keys.append(frozenset(k))
        capsule.append(_vec3(_need(tick, "capsule", f"{w}.capsule", fail), f"{w}.capsule", fail))
        yaw.append(_num(_need(tick, "yaw", f"{w}.yaw", fail), f"{w}.yaw", fail))
        half.append(_num(_need(tick, "half_height", f"{w}.half_height", fail), f"{w}.half_height", fail))
        g = _need(tick, "on_ground", f"{w}.on_ground", fail)
        if not isinstance(g, bool):
            fail(f"{w}.on_ground must be true or false")
        ground.append(g)
        vel.append(_vec3(_need(tick, "vel", f"{w}.vel", fail), f"{w}.vel", fail))
        b = _need(tick, "bones", f"{w}.bones", fail)
        if not isinstance(b, dict):
            fail(f"{w}.bones must be an object")
        for bone in REQUIRED_BONES:
            if bone not in b:
                fail(f"{w}.bones has no {bone}")
            bones[bone].append(_vec3(b[bone], f"{w}.bones.{bone}", fail))
        if has_root_yaw:
            root_yaw.append(_num(_need(tick, "root_yaw", f"{w}.root_yaw", fail), f"{w}.root_yaw", fail))
    return Scene(
        name=strings["scene"],
        condition=strings["condition"],
        pawn_class=strings["pawn_class"],
        profile=strings["profile"],
        map=strings["map"],
        speeds=speed_values,
        t=np.array(t),
        dt=np.array(dt),
        keys=tuple(keys),
        capsule=np.array(capsule),
        yaw=np.array(yaw),
        half_height=np.array(half),
        on_ground=np.array(ground, dtype=bool),
        vel=np.array(vel),
        bones={bone: np.array(v) for bone, v in bones.items()},
        root_yaw=np.array(root_yaw) if has_root_yaw else None,
    )


# ---- planted foot (header-identical) -----------------------------------------------------------------------


def _steps_cm(xyz: np.ndarray) -> np.ndarray:
    """Horizontal distance between consecutive samples, sqrt(dx*dx + dy*dy) as in the header."""
    xyz = np.asarray(xyz, dtype=float).reshape(-1, 3)
    with np.errstate(invalid="ignore", over="ignore"):
        dx = np.diff(xyz[:, 0])
        dy = np.diff(xyz[:, 1])
        return np.sqrt(dx * dx + dy * dy)


def planted_mask(z: np.ndarray, on_ground: np.ndarray) -> np.ndarray:
    """Per sample: capsule on the ground, z finite and z <= (lowest finite on-ground z) + 2.5 cm."""
    z = np.asarray(z, dtype=float)
    base = np.asarray(on_ground, dtype=bool) & np.isfinite(z)
    if not base.any():
        return np.zeros(z.shape, dtype=bool)
    floor = z[base].min()
    with np.errstate(invalid="ignore"):
        return base & (z <= floor + PLANTED_TOLERANCE_CM)


def planted_travel_cm(xyz: np.ndarray, on_ground: np.ndarray) -> float:
    """PlantedTravelCm: horizontal travel of one foot bone between consecutive planted samples."""
    xyz = np.asarray(xyz, dtype=float).reshape(-1, 3)
    if len(xyz) < 2:
        return 0.0
    mask = planted_mask(xyz[:, 2], on_ground)
    pair = mask[:-1] & mask[1:]
    step = _steps_cm(xyz)
    keep = pair & np.isfinite(step)
    return float(step[keep].sum())


def planted_slip_cm_per_m(planted_travel_cm_sum: float, capsule_travel_cm: float) -> float:
    """PlantedSlipCmPerM: cm of planted-foot travel per metre of capsule travel; 0 below 1 cm."""
    if (
        not math.isfinite(planted_travel_cm_sum)
        or not math.isfinite(capsule_travel_cm)
        or capsule_travel_cm < MIN_CAPSULE_TRAVEL_CM
    ):
        return 0.0
    return planted_travel_cm_sum / (capsule_travel_cm / 100.0)


def capsule_travel_cm(capsule: np.ndarray) -> float:
    """Horizontal path length of the capsule (sum of the steps between consecutive ticks)."""
    return float(_steps_cm(capsule).sum())


def scene_planted_slip(scene: Scene) -> float:
    travel = sum(planted_travel_cm(scene.bones[b], scene.on_ground) for b in FOOT_BONES)
    return planted_slip_cm_per_m(travel, capsule_travel_cm(scene.capsule))


def slip_frames(scene: Scene) -> tuple[int, int]:
    """(tick pairs with a planted foot faster than 15 cm/s, tick pairs with a planted foot)."""
    dts = np.diff(scene.t)
    slipping = np.zeros(len(dts), dtype=bool)
    planted_any = np.zeros(len(dts), dtype=bool)
    for bone in FOOT_BONES:
        xyz = scene.bones[bone]
        mask = planted_mask(xyz[:, 2], scene.on_ground)
        both = mask[:-1] & mask[1:]
        speed = _steps_cm(xyz) / dts
        planted_any |= both
        slipping |= both & (speed > SLIP_SPEED_CM_S)
    return int(slipping.sum()), int(planted_any.sum())


# ---- V-11 legacy -------------------------------------------------------------------------------------------


def legacy_baseline_cm(z: np.ndarray, on_ground: np.ndarray) -> float | None:
    """2nd percentile (numpy method="linear") of z over on-ground ticks; None without such ticks."""
    z = np.asarray(z, dtype=float)
    g = np.asarray(on_ground, dtype=bool)
    if not g.any():
        return None
    return float(np.percentile(z[g], LEGACY_PERCENTILE, method="linear"))


def legacy_moves_cm(scene: Scene) -> np.ndarray:
    """Per tick from the second on: smallest step of a socket planted on that tick, inf without one."""
    moves = np.full(len(scene.t) - 1, np.inf)
    for socket in LEGACY_SOCKETS:
        xyz = scene.bones[socket]
        base = legacy_baseline_cm(xyz[:, 2], scene.on_ground)
        if base is None:
            continue
        planted = scene.on_ground & (xyz[:, 2] <= base + PLANTED_TOLERANCE_CM)
        moves = np.minimum(moves, np.where(planted[1:], _steps_cm(xyz), np.inf))
    return moves


def legacy_v11_slip(scene: Scene) -> float:
    moves = legacy_moves_cm(scene)
    total = float(moves[np.isfinite(moves)].sum())
    return planted_slip_cm_per_m(total, capsule_travel_cm(scene.capsule))


# ---- table B -----------------------------------------------------------------------------------------------


def horizontal_speed(vel: np.ndarray) -> np.ndarray:
    """|vel| in the XY plane (z is ignored)."""
    vel = np.asarray(vel, dtype=float).reshape(-1, 3)
    return np.sqrt(vel[:, 0] * vel[:, 0] + vel[:, 1] * vel[:, 1])


def press_index(keys: Sequence[frozenset[str]], key: str) -> int | None:
    """First tick holding ``key`` whose previous tick did not (tick 0 counts when it holds the key)."""
    for i, held in enumerate(keys):
        if key in held and (i == 0 or key not in keys[i - 1]):
            return i
    return None


def release_index(keys: Sequence[frozenset[str]], key: str, after: int) -> int | None:
    """First tick after ``after`` that does not hold ``key``."""
    for i in range(after + 1, len(keys)):
        if key not in keys[i]:
            return i
    return None


def reaction_time_s(
    t: np.ndarray, speed: np.ndarray, keys: Sequence[frozenset[str]], key: str, target_cm_s: float
) -> float | None:
    """t[j] - t[k] for the press tick k and the first tick j >= k with speed >= 0.9 x target."""
    k = press_index(keys, key)
    if k is None:
        return None
    hits = np.nonzero(speed[k:] >= REACTION_FRACTION * target_cm_s)[0]
    if len(hits) == 0:
        return None
    return float(t[k + hits[0]] - t[k])


def stop_after_release(
    t: np.ndarray, capsule: np.ndarray, speed: np.ndarray, keys: Sequence[frozenset[str]], key: str
) -> tuple[float, float] | None:
    """(t[j] - t[r], capsule path r..j) for the release tick r and the first tick j >= r below 1 cm/s."""
    k = press_index(keys, key)
    if k is None:
        return None
    r = release_index(keys, key, k)
    if r is None:
        return None
    hits = np.nonzero(speed[r:] < STOP_SPEED_CM_S)[0]
    if len(hits) == 0:
        return None
    j = r + int(hits[0])
    return float(t[j] - t[r]), capsule_travel_cm(capsule[r : j + 1])


# ---- Offset Root Bone --------------------------------------------------------------------------------------


def offset_root_distance_cm(capsule: np.ndarray, root: np.ndarray) -> np.ndarray:
    capsule = np.asarray(capsule, dtype=float).reshape(-1, 3)
    root = np.asarray(root, dtype=float).reshape(-1, 3)
    dx = root[:, 0] - capsule[:, 0]
    dy = root[:, 1] - capsule[:, 1]
    return np.sqrt(dx * dx + dy * dy)


def offset_yaw_deg(yaw: np.ndarray, root_yaw: np.ndarray, mesh_yaw_deg: float = MESH_YAW_DEG) -> np.ndarray:
    d = np.asarray(root_yaw, dtype=float) - (np.asarray(yaw, dtype=float) + mesh_yaw_deg)
    return (d + 180.0) % 360.0 - 180.0


# ---- report ------------------------------------------------------------------------------------------------


def _f3(value: float | None) -> str:
    return "-" if value is None else f"{value:.3f}"


def report_row(scene: Scene) -> list[str]:
    speed = horizontal_speed(scene.vel)
    react = reaction_time_s(scene.t, speed, scene.keys, REPORT_KEY, scene.speeds[REPORT_SPEED])
    stop = stop_after_release(scene.t, scene.capsule, speed, scene.keys, REPORT_KEY)
    slipping, planted = slip_frames(scene)
    moved = capsule_travel_cm(scene.capsule) >= MIN_CAPSULE_TRAVEL_CM
    slip = scene_planted_slip(scene) if moved and planted > 0 else None
    legacy = legacy_v11_slip(scene) if moved and np.isfinite(legacy_moves_cm(scene)).any() else None
    offset = offset_root_distance_cm(scene.capsule, scene.bones["root"])
    yaw_max = None
    if scene.root_yaw is not None:
        yaw_max = float(np.abs(offset_yaw_deg(scene.yaw, scene.root_yaw)).max())
    return [
        scene.name,
        scene.condition,
        str(len(scene.t)),
        _f3(capsule_travel_cm(scene.capsule) / 100.0),
        _f3(slip),
        f"{slipping}/{planted}",
        _f3(legacy),
        _f3(react),
        _f3(None if stop is None else stop[0]),
        _f3(None if stop is None else stop[1]),
        _f3(float(offset.max())),
        _f3(float(np.percentile(offset, 95.0, method="linear"))),
        _f3(yaw_max),
    ]


def format_report(scenes: Sequence[Scene], markdown: bool = False) -> str:
    rows = [report_row(s) for s in scenes]
    if markdown:
        lines = ["| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
        lines += ["| " + " | ".join(r) + " |" for r in rows]
    else:
        lines = ["\t".join(COLUMNS)] + ["\t".join(r) for r in rows]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m golmok_tools.locomotion_metrics", description=__doc__.split("\n")[0]
    )
    sub = p.add_subparsers(dest="command", required=True)
    rep = sub.add_parser("report", help="one row of metrics per tick file")
    rep.add_argument("ticks", nargs="+", type=Path, help="golmok-locomotion-ticks/1 JSON files")
    rep.add_argument("--markdown", action="store_true", help="markdown table instead of tab-separated text")
    args = p.parse_args(argv)
    scenes = []
    for path in args.ticks:
        try:
            scenes.append(load_ticks(path))
        except TicksError as exc:
            print(f"locomotion_metrics: error: {exc}", file=sys.stderr)
            return 2
        except OSError as exc:
            print(
                f"locomotion_metrics: error: {path.name}: cannot read file ({type(exc).__name__})",
                file=sys.stderr,
            )
            return 2
    sys.stdout.write(format_report(scenes, markdown=args.markdown))
    return 0


if __name__ == "__main__":
    sys.exit(main())
