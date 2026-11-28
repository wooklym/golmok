"""J-24, J-24b: golmok_tools.locomotion_metrics (pc-verify-v08b.md section 9-2) on synthetic ticks.

Expected values are closed-form (worked in the docstring of each test). The planted-foot functions are
also compared with GolmokLocomotionMath.h through tools/tests/fixtures/ue/locomotionmath_driver.cpp, built
the same way as test_ue_locomotion_math.py (skipped without g++/clang++/c++ on PATH).
"""

from __future__ import annotations

import json
import math
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from test_ue_locomotion_math import DRIVER, HEADER_DIR, _planted_command, run

from golmok_tools import locomotion_metrics as lm

FIXTURE = Path(__file__).parent / "fixtures/locomotion/ticks_min.json"
TOOLS = Path(__file__).resolve().parents[1]

REPORT_TSV = (
    "scene\tcondition\tticks\tcapsule_m\tplanted_slip_cm_per_m\tslip_frames\tlegacy_v11_slip_cm_per_m\t"
    "walk_react_s\twalk_stop_s\twalk_stop_cm\toffset_max_cm\toffset_p95_cm\toffset_yaw_max_deg\n"
    "S1\tp0\t8\t0.630\t5.556\t1/6\t37.302\t0.300\t0.200\t5.000\t4.000\t3.650\t5.000\n"
)
REPORT_MD = (
    "| scene | condition | ticks | capsule_m | planted_slip_cm_per_m | slip_frames "
    "| legacy_v11_slip_cm_per_m | walk_react_s | walk_stop_s | walk_stop_cm "
    "| offset_max_cm | offset_p95_cm | offset_yaw_max_deg |\n"
    "|---|---|---|---|---|---|---|---|---|---|---|---|---|\n"
    "| S1 | p0 | 8 | 0.630 | 5.556 | 1/6 | 37.302 | 0.300 | 0.200 | 5.000 | 4.000 | 3.650 | 5.000 |\n"
)


def foot(points):
    return np.array(points, dtype=float).reshape(-1, 3)


def scene_from(data: dict, tmp_path: Path, name: str = "scene.json") -> lm.Scene:
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return lm.load_ticks(path)


def fixture_data() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def synthetic_scene(t, foot_l, foot_r, dt) -> lm.Scene:
    """A grounded scene without keys or velocity; capsule, root and balls stay at the origin."""
    n = len(t)
    still = foot([(0, 0, 0)] * n)
    return lm.Scene(
        name="T",
        condition="c",
        pawn_class="P",
        profile="p",
        map="m",
        speeds={"walk": 180.0, "run": 500.0},
        t=np.array(t, dtype=float),
        dt=np.array(dt, dtype=float),
        keys=tuple(frozenset() for _ in range(n)),
        capsule=still,
        yaw=np.zeros(n),
        half_height=np.full(n, 92.0),
        on_ground=np.ones(n, dtype=bool),
        vel=np.zeros((n, 3)),
        bones={
            "root": still,
            "foot_l": foot(foot_l),
            "foot_r": foot(foot_r),
            "ball_l": still,
            "ball_r": still,
        },
        root_yaw=None,
    )


# ---- planted foot ------------------------------------------------------------------------------------------


def test_planted_foot_is_zero():
    """A foot fixed at z 10 for 11 ticks while the capsule moves 100 cm: travel 0, slip 0 cm/m."""
    f = foot([(0, 10, 10)] * 11)
    ground = np.ones(11, dtype=bool)
    assert lm.planted_travel_cm(f, ground) == 0.0
    capsule = foot([(10.0 * i, 0, 92) for i in range(11)])
    assert lm.capsule_travel_cm(capsule) == pytest.approx(100.0, rel=1e-12)
    assert lm.planted_slip_cm_per_m(0.0, 100.0) == 0.0


@pytest.mark.parametrize("rate", [0.03, 0.1])
def test_constant_slip_n_cm_per_m(rate):
    """Both feet planted (z 10) slide `rate` cm per tick while the capsule moves 1 cm per tick for 100 steps:
    each foot travels 100 x rate cm, the capsule 100 cm, so slip = 2 x 100 x rate / 1 m = 200 x rate cm/m."""
    n = 101
    ground = np.ones(n, dtype=bool)
    left = foot([(rate * i, 10, 10) for i in range(n)])
    right = foot([(rate * i, -10, 10) for i in range(n)])
    capsule = foot([(1.0 * i, 0, 92) for i in range(n)])
    travel = lm.planted_travel_cm(left, ground) + lm.planted_travel_cm(right, ground)
    assert travel == pytest.approx(2 * 100 * rate, rel=1e-9)
    assert lm.planted_slip_cm_per_m(travel, lm.capsule_travel_cm(capsule)) == pytest.approx(
        200 * rate, rel=1e-9
    )


def test_lifted_foot_and_airborne_ticks_are_excluded():
    """x moves 1 cm per tick. Tick 2 is lifted (z 20) and ticks 4-5 are airborne (z 0 there does not set the
    floor, which stays 10). Planted pairs: 0-1 and 6-7 only (2-3 has a lifted tick, 3-4/4-5/5-6 an airborne
    one), so the travel is 2 cm."""
    f = foot([(0, 0, 10), (1, 0, 10), (2, 0, 20), (3, 0, 10), (4, 0, 0), (5, 0, 0), (6, 0, 10), (7, 0, 10)])
    ground = np.array([True, True, True, True, False, False, True, True])
    assert lm.planted_mask(f[:, 2], ground).tolist() == [True, True, False, True, False, False, True, True]
    assert lm.planted_travel_cm(f, ground) == pytest.approx(2.0, rel=1e-12)
    assert lm.planted_travel_cm(f, np.zeros(8, dtype=bool)) == 0.0


def test_planted_boundary_12_6_is_not_planted():
    """test_ue_locomotion_math.py:316-321: floor 10, 12.5 is planted, 12.6 > 10 + 2.5 is not: 2.0 + 0.5."""
    samples = [
        (0, 0, 10),
        (1, 0, 10.5),
        (2, 0, 11),
        (20, 0, 30),
        (40, 0, 12.4),
        (40.5, 0, 12.5),
        (41, 0, 12.6),
    ]
    assert lm.planted_travel_cm(foot(samples), np.ones(7, dtype=bool)) == pytest.approx(2.5, rel=1e-12)


def test_capsule_below_one_cm_gives_zero_slip():
    """5 cm of planted travel: 0 when the capsule moved 0.99 cm, 5 / 0.01 m = 500 cm/m at exactly 1 cm."""
    assert lm.planted_slip_cm_per_m(5.0, 0.99) == 0.0
    assert lm.planted_slip_cm_per_m(5.0, 1.0) == pytest.approx(500.0, rel=1e-12)
    assert lm.planted_slip_cm_per_m(math.nan, 200.0) == 0.0
    assert lm.planted_slip_cm_per_m(30.0, math.inf) == 0.0


def test_slip_frames_counts_pairs_faster_than_15_cm_s():
    """Fixture: planted foot pairs at ticks 1, 2, 3, 7 (foot_l) and 4, 5 (foot_r) = 6; only tick 4 (foot_r
    2 cm in 0.1 s = 20 cm/s) is faster than 15 cm/s (foot_l 1 cm in 0.1 s = 10 cm/s is not)."""
    assert lm.slip_frames(lm.load_ticks(FIXTURE)) == (1, 6)


def test_slip_frames_is_strictly_above_15_cm_s_from_t_differences():
    """J-24b: foot_l steps 1.859375, 1.875 and 1.890625 cm in 0.125 s (14.875, 15.0 and 15.125 cm/s, exact in
    binary) while foot_r stays: only 15.125 > 15 counts, (1, 3). The dt field says 0.25 s, which would halve
    the speeds; slip_frames divides by the t differences."""
    xs = [0.0, 1.859375, 3.734375, 5.625]
    scene = synthetic_scene(
        [0.0, 0.125, 0.25, 0.375], [(x, 10, 10) for x in xs], [(0, -10, 10)] * 4, dt=[0.25] * 4
    )
    assert lm.slip_frames(scene) == (1, 3)


# ---- V-11 legacy -------------------------------------------------------------------------------------------


def test_legacy_baseline_is_numpy_linear_p2():
    """z = 0..25 (26 values): rank 0.02 x 25 = 0.5, linear interpolation 0.5 (lower/nearest would give 0)."""
    z = np.arange(26, dtype=float)
    assert lm.legacy_baseline_cm(z, np.ones(26, dtype=bool)) == pytest.approx(0.5, rel=1e-12)
    assert lm.legacy_baseline_cm(z, np.zeros(26, dtype=bool)) is None


def test_legacy_takes_the_smallest_planted_socket_step(tmp_path):
    """Fixture with ball_l moved 4 cm less than foot_l on tick 6 (step 16 instead of 20): legacy sum
    23.5 - 20 + 16 = 19.5 cm over 0.63 m = 30.952... cm/m; the unified slip stays 3.5 / 0.63."""
    data = fixture_data()
    data["ticks"][6]["bones"]["ball_l"][0] -= 4
    data["ticks"][7]["bones"]["ball_l"][0] -= 4
    scene = scene_from(data, tmp_path)
    assert lm.legacy_v11_slip(scene) == pytest.approx(19.5 / 0.63, rel=1e-9)
    assert lm.scene_planted_slip(scene) == pytest.approx(3.5 / 0.63, rel=1e-9)


def test_legacy_counts_a_tick_planted_alone():
    """Fixture: legacy = (0 + 1 + 0 + 2 + 0 + 20 + 0.5) / 0.63 = 37.30...; tick 6 (foot_l lands 20 cm ahead)
    counts in the legacy rule (planted on that tick alone) but not in the unified one (both ticks)."""
    scene = lm.load_ticks(FIXTURE)
    assert lm.legacy_v11_slip(scene) == pytest.approx(23.5 / 0.63, rel=1e-9)
    assert lm.scene_planted_slip(scene) == pytest.approx(3.5 / 0.63, rel=1e-9)


def test_legacy_ignores_airborne_ticks(tmp_path):
    """J-24b: fixture with ticks 4-5 airborne and every socket at z 0 there. Baselines over the six grounded
    ticks (numpy linear p2, rank 0.1): foot_l 10, foot_r 10.1, ball_l 5, ball_r 5.1. Ticks 4-5 add nothing,
    so the legacy sum is 0 + 1 + 0 + 0 + 0 + 20 + 0.5 = 21.5 cm over 0.63 m (the fixture's 23.5 has 2 on tick
    4). Without the on-ground test z 0 is planted (23.5 again); a baseline over all ticks is 0 (sum 0). The
    report prints it although ticks 4-5 have no planted socket: 34.127."""
    data = fixture_data()
    for i in (4, 5):
        data["ticks"][i]["on_ground"] = False
        for socket in lm.LEGACY_SOCKETS:
            data["ticks"][i]["bones"][socket][2] = 0
    scene = scene_from(data, tmp_path)
    assert lm.legacy_v11_slip(scene) == pytest.approx(21.5 / 0.63, rel=1e-9)
    assert lm.report_row(scene)[6] == "34.127"


# ---- table B -----------------------------------------------------------------------------------------------


def test_reaction_reaches_exactly_0_9_of_target():
    """Press on tick 1 (t 0.1), target 180 cm/s, threshold 162: 161.99 on tick 2 is not enough, exactly 162 on
    tick 3 is (>=), so 0.3 - 0.1 = 0.2 s. Without the press or without reaching 162: None."""
    t = np.array([0.0, 0.1, 0.2, 0.3, 0.4])
    speed = np.array([0.0, 0.0, 161.99, 162.0, 180.0])
    keys = (frozenset(), frozenset({"W"}), frozenset({"W"}), frozenset({"W"}), frozenset({"W"}))
    assert lm.reaction_time_s(t, speed, keys, "W", 180.0) == pytest.approx(0.2, rel=1e-9)
    assert lm.reaction_time_s(t, speed, keys, "LeftShift", 180.0) is None
    assert lm.reaction_time_s(t, speed, keys, "W", 500.0) is None


def test_reaction_counts_the_press_tick_itself():
    """J-24b, table B "키 입력부터": the search starts on the press tick k (j >= k). 170 cm/s already on the
    press tick 1 gives 0.0 s; a search from k + 1 would give 0.1 s. A key held from tick 0 to the last tick
    is pressed on tick 0."""
    t = np.array([0.0, 0.1, 0.2])
    speed = np.array([0.0, 170.0, 180.0])
    keys = (frozenset(), frozenset({"W"}), frozenset({"W"}))
    assert lm.reaction_time_s(t, speed, keys, "W", 180.0) == 0.0
    assert lm.press_index((frozenset({"W"}),) * 3, "W") == 0


def test_horizontal_speed_uses_x_and_y_only():
    """J-24b: vel (3, 4, 7) is sqrt(3 * 3 + 4 * 4) = 5 cm/s (z is ignored)."""
    assert lm.horizontal_speed(np.array([[3.0, 4.0, 7.0]])).tolist() == [5.0]


def test_stop_time_and_distance_after_release():
    """Release on tick 2 (t 0.2); speed 0.99 cm/s first on tick 4 (t 0.4): 0.2 s and the capsule path from
    tick 2 to tick 4, 3 + 4 = 7 cm (the step into tick 2 does not count)."""
    t = np.array([0.0, 0.1, 0.2, 0.3, 0.4, 0.5])
    capsule = foot([(0, 0, 92), (10, 0, 92), (20, 0, 92), (23, 0, 92), (27, 0, 92), (27, 0, 92)])
    speed = np.array([0.0, 100.0, 50.0, 1.0, 0.99, 0.0])
    keys = (frozenset({"W"}), frozenset({"W"}), frozenset(), frozenset(), frozenset(), frozenset())
    stop = lm.stop_after_release(t, capsule, speed, keys, "W")
    assert stop is not None
    assert stop[0] == pytest.approx(0.2, rel=1e-9)
    assert stop[1] == pytest.approx(7.0, rel=1e-12)
    held = tuple(frozenset({"W"}) for _ in range(6))
    assert lm.stop_after_release(t, capsule, speed, held, "W") is None


def test_stop_counts_the_release_tick_itself():
    """J-24b: release on tick 2 with 0.5 cm/s already there gives (0.0 s, 0.0 cm) (j >= r). A search from
    r + 1 would give tick 3: 0.1 s and the 4 cm step from tick 2 to tick 3."""
    t = np.array([0.0, 0.1, 0.2, 0.3])
    capsule = foot([(0, 0, 92), (10, 0, 92), (20, 0, 92), (24, 0, 92)])
    speed = np.array([0.0, 100.0, 0.5, 0.0])
    keys = (frozenset({"W"}), frozenset({"W"}), frozenset(), frozenset())
    assert lm.stop_after_release(t, capsule, speed, keys, "W") == (0.0, 0.0)


# ---- Offset Root Bone --------------------------------------------------------------------------------------


def test_offset_root_bone_distance_and_yaw_correction():
    """Root 3-4-5 cm from the capsule. Yaw: root = capsule - 90 is 0; +3 and +5 read 3 and 5; capsule -170
    with root 95 is 95 - (-260) = 355, wrapped to -5."""
    capsule = foot([(0, 0, 92), (10, 0, 92)])
    root = foot([(3, 4, 0), (10, 0, 0)])
    assert lm.offset_root_distance_cm(capsule, root).tolist() == [5.0, 0.0]
    yaw = np.array([0.0, 0.0, 179.0, -170.0])
    root_yaw = np.array([-90.0, -87.0, 94.0, 95.0])
    assert lm.offset_yaw_deg(yaw, root_yaw) == pytest.approx([0.0, 3.0, 5.0, -5.0], abs=1e-12)


# ---- loader errors (rule 8: each message triggered once) ---------------------------------------------------


def _drop(key):
    def edit(d):
        del d[key]

    return edit


LOADER_CASES = [
    ("missing-schema", _drop("schema"), "missing field schema"),
    ("schema", lambda d: d.update(schema="golmok-locomotion-ticks/2"),
     "schema is 'golmok-locomotion-ticks/2', expected 'golmok-locomotion-ticks/1'"),
    ("scene", _drop("scene"), "missing field scene"),
    ("map-type", lambda d: d.update(map=3), "map must be a string"),
    ("speeds-type", lambda d: d.update(speeds=[180, 500]), "speeds must be an object"),
    ("speeds-walk", lambda d: d["speeds"].pop("walk"), "missing field speeds.walk"),
    ("ticks-type", lambda d: d.update(ticks={}), "ticks must be a list"),
    ("one-tick", lambda d: d.update(ticks=d["ticks"][:1]), "scene has 1 tick(s), need at least 2"),
    ("tick-type", lambda d: d["ticks"].__setitem__(2, []), "ticks[2] must be an object"),
    ("tick-field", lambda d: d["ticks"][2].pop("vel"), "missing field ticks[2].vel"),
    ("non-finite", lambda d: d["ticks"][3]["capsule"].__setitem__(1, math.nan),
     "non-finite value in ticks[3].capsule[1]"),
    ("number-type", lambda d: d["ticks"][1].update(yaw="0"), "ticks[1].yaw must be a number"),
    ("vec-length", lambda d: d["ticks"][1].update(vel=[0, 0]), "ticks[1].vel must be a list of 3 numbers"),
    ("t-order", lambda d: d["ticks"][4].update(t=0.3), "ticks[4].t is not after ticks[3].t"),
    ("keys-type", lambda d: d["ticks"][0].update(keys="W"), "ticks[0].keys must be a list of strings"),
    ("on-ground", lambda d: d["ticks"][5].update(on_ground=1), "ticks[5].on_ground must be true or false"),
    ("bones-type", lambda d: d["ticks"][3].update(bones=[]), "ticks[3].bones must be an object"),
    ("missing-bone", lambda d: d["ticks"][6]["bones"].pop("ball_r"), "ticks[6].bones has no ball_r"),
    ("root-yaw", lambda d: d["ticks"][7].pop("root_yaw"), "missing field ticks[7].root_yaw"),
    ("bool-number", lambda d: d["ticks"][1].update(yaw=True), "ticks[1].yaw must be a number"),
    ("huge-int", lambda d: d["ticks"][1].update(yaw=10**400), "non-finite value in ticks[1].yaw"),
]  # fmt: skip


@pytest.mark.parametrize(("case", "edit", "message"), LOADER_CASES, ids=[c[0] for c in LOADER_CASES])
def test_loader_error_messages(tmp_path, case, edit, message):
    data = fixture_data()
    edit(data)
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(lm.TicksError) as info:
        lm.load_ticks(path)
    assert str(info.value) == f"bad.json: {message}"


def test_loader_rejects_non_object_and_bad_json(tmp_path):
    path = tmp_path / "list.json"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(lm.TicksError, match=r"^list\.json: top level is not an object$"):
        lm.load_ticks(path)
    path.write_text("{\n  nope", encoding="utf-8")
    with pytest.raises(lm.TicksError, match=r"^list\.json: not valid JSON \(line 2\)$"):
        lm.load_ticks(path)


def test_loader_rejects_bytes_that_are_not_utf8_and_numbers_too_long(tmp_path):
    """J-24b: bytes ff fe fail as UTF-8 at byte 0; a 5001-digit integer is beyond Python's int string limit
    (4300 digits), which json reports as a plain ValueError."""
    path = tmp_path / "raw.json"
    path.write_bytes(b"\xff\xfe{}")
    with pytest.raises(lm.TicksError, match=r"^raw\.json: not valid UTF-8 \(byte 0\)$"):
        lm.load_ticks(path)
    path.write_text('{"schema": 1' + "0" * 5000 + "}", encoding="utf-8")
    with pytest.raises(lm.TicksError, match=r"^raw\.json: not valid JSON \(number too long\)$"):
        lm.load_ticks(path)


def test_loader_reads_the_fixture():
    scene = lm.load_ticks(FIXTURE)
    assert (scene.name, scene.condition, scene.pawn_class, scene.profile) == ("S1", "p0", "BP_V08b_P0", "p0")
    assert scene.speeds == {"walk": 180.0, "run": 500.0}
    assert scene.capsule.shape == (8, 3) and scene.bones["ball_r"].shape == (8, 3)
    assert scene.keys[1] == frozenset({"W"}) and scene.root_yaw is not None


def test_root_yaw_is_optional(tmp_path):
    data = fixture_data()
    for tick in data["ticks"]:
        del tick["root_yaw"]
    scene = scene_from(data, tmp_path)
    assert scene.root_yaw is None
    assert lm.report_row(scene)[-1] == "-"


# ---- report ------------------------------------------------------------------------------------------------


def test_report_is_byte_exact(capsys):
    assert lm.main(["report", str(FIXTURE)]) == 0
    assert capsys.readouterr().out == REPORT_TSV
    assert lm.main(["report", "--markdown", str(FIXTURE)]) == 0
    assert capsys.readouterr().out == REPORT_MD


def test_report_runs_as_module_with_two_files(tmp_path):
    other = tmp_path / "ticks_b.json"
    data = fixture_data()
    data["scene"] = "S2"
    other.write_text(json.dumps(data), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "golmok_tools.locomotion_metrics", "report", str(FIXTURE), str(other)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=TOOLS,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    second = REPORT_TSV.splitlines()[1].replace("S1\t", "S2\t", 1)
    assert result.stdout == REPORT_TSV + second + "\n"


def test_report_error_exit_code(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    data = fixture_data()
    data["schema"] = "x"
    bad.write_text(json.dumps(data), encoding="utf-8")
    assert lm.main(["report", str(FIXTURE), str(bad)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "locomotion_metrics: error: bad.json: schema is 'x', expected 'golmok-locomotion-ticks/1'\n"
    )


def test_report_unreadable_files_exit_2(tmp_path, capsys):
    """J-24b: a missing file and a directory end in one error line and exit code 2 (Windows raises
    PermissionError for a directory, macOS and Linux IsADirectoryError)."""
    assert lm.main(["report", str(tmp_path / "nope.json")]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "locomotion_metrics: error: nope.json: cannot read file (FileNotFoundError)\n"
    folder = tmp_path / "ticks_dir"
    folder.mkdir()
    assert lm.main(["report", str(folder)]) == 2
    err = capsys.readouterr().err
    assert re.fullmatch(
        r"locomotion_metrics: error: ticks_dir: cannot read file \((IsADirectoryError|PermissionError)\)\n",
        err,
    )


def test_report_argument_errors_use_the_subcommand_prefix(capsys):
    """J-24b: argparse exits 2; errors of the report subcommand carry the prefix '... report: error:', top
    level errors '...: error:'."""
    with pytest.raises(SystemExit) as info:
        lm.main(["report"])
    assert info.value.code == 2
    assert capsys.readouterr().err.splitlines()[-1] == (
        "python -m golmok_tools.locomotion_metrics report: error: the following arguments are required: ticks"
    )
    with pytest.raises(SystemExit) as info:
        lm.main(["bogus"])
    assert info.value.code == 2
    last = capsys.readouterr().err.splitlines()[-1]
    assert last.startswith(
        "python -m golmok_tools.locomotion_metrics: error: argument command: invalid choice"
    )


def test_report_reads_diagonal_velocity(tmp_path):
    """J-24b: fixture vel (v, 0, 0) turned into (3/5 v, 4/5 v, 0) has the same horizontal speed (180 becomes
    108, 144), so the row is the fixture's row (walk 0.300, 0.200, 5.000)."""
    data = fixture_data()
    for tick in data["ticks"]:
        v = tick["vel"][0]
        tick["vel"] = [v * 3 / 5, v * 4 / 5, 0]
    assert lm.report_row(scene_from(data, tmp_path)) == REPORT_TSV.splitlines()[1].split("\t")


def test_report_yaw_max_is_the_largest_absolute_difference(tmp_path):
    """J-24b: fixture root_yaw of tick 5 set to -97: differences 0, 0, 2, 5, 0, -7, 0, 0, so the column is
    7.000 (without abs() it would read 5.000)."""
    data = fixture_data()
    data["ticks"][5]["root_yaw"] = -97
    assert lm.report_row(scene_from(data, tmp_path))[-1] == "7.000"


def test_report_prints_dash_without_slip_data(tmp_path):
    """J-24b: columns capsule_m, planted_slip_cm_per_m, slip_frames, legacy_v11_slip_cm_per_m. All ticks
    airborne: the capsule moved 0.63 m but no pair or socket is planted. Only ticks 0-1 grounded: one planted
    pair (foot_l), a real 0.000. Capsule fixed at x 0: path below 1 cm. Capsule path exactly 1 cm (x 0.5, 1):
    3.5 cm and 23.5 cm over 0.01 m. Feet fixed at x 0 while the capsule moves: a real 0.000."""
    data = fixture_data()
    for tick in data["ticks"]:
        tick["on_ground"] = False
    assert lm.report_row(scene_from(data, tmp_path, "air.json"))[3:7] == ["0.630", "-", "0/0", "-"]
    data["ticks"][0]["on_ground"] = True
    data["ticks"][1]["on_ground"] = True
    assert lm.report_row(scene_from(data, tmp_path, "two.json"))[3:7] == ["0.630", "0.000", "0/1", "0.000"]
    data = fixture_data()
    for tick in data["ticks"]:
        tick["capsule"][0] = 0
    assert lm.report_row(scene_from(data, tmp_path, "still.json"))[3:7] == ["0.000", "-", "1/6", "-"]
    for tick, x in zip(data["ticks"], [0, 0, 0.5, 1, 1, 1, 1, 1], strict=True):
        tick["capsule"][0] = x
    assert lm.report_row(scene_from(data, tmp_path, "one.json"))[3:7] == [
        "0.010",
        "350.000",
        "1/6",
        "2350.000",
    ]
    data = fixture_data()
    for tick in data["ticks"]:
        tick["bones"]["foot_l"][0] = 0
        tick["bones"]["foot_r"][0] = 0
    assert lm.report_row(scene_from(data, tmp_path, "feet.json"))[4] == "0.000"
    data = fixture_data()
    for i, tick in enumerate(data["ticks"]):
        tick["on_ground"] = i % 2 == 0
    assert lm.report_row(scene_from(data, tmp_path, "even.json"))[3:7] == ["0.630", "-", "0/0", "36.508"]
    data = fixture_data()
    for tick, x in zip(data["ticks"], [0, 0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5], strict=True):
        tick["capsule"][0] = x
    assert lm.report_row(scene_from(data, tmp_path, "half.json"))[3:7] == ["0.005", "-", "1/6", "-"]


# ---- acceptance (a): the header through the C++ driver -----------------------------------------------------


@pytest.fixture(scope="module")
def driver(tmp_path_factory):
    # Same build as test_ue_locomotion_math.py's driver fixture (copied: a pytest fixture is not imported).
    compiler = next((p for name in ("g++", "clang++", "c++") if (p := shutil.which(name))), None)
    if not compiler:
        pytest.skip("no g++/clang++ on PATH")
    output = tmp_path_factory.mktemp("locomotionmetrics") / (
        "driver.exe" if sys.platform == "win32" else "driver"
    )
    result = subprocess.run(
        [compiler, "-std=c++17", "-ffp-contract=off", "-Wall", "-Wextra", "-Werror", "-pedantic", "-Wshadow",
         f"-I{HEADER_DIR}", str(DRIVER), "-o", str(output)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )  # fmt: skip
    assert result.returncode == 0 and not result.stderr.strip(), result.stdout + result.stderr
    return output


SPECIAL = (math.nan, math.inf, -math.inf)


def _random_samples(rng: random.Random, special: bool):
    samples = []
    for _ in range(rng.randint(0, 60)):
        s = [rng.uniform(-50, 50), rng.uniform(-50, 50), rng.uniform(0, 8), rng.random() > 0.1]
        if special and rng.random() < 0.1:
            s[rng.randrange(3)] = rng.choice(SPECIAL)
        samples.append(tuple(s))
    return samples


def _python_planted(samples) -> float:
    xyz = np.array([s[:3] for s in samples], dtype=float).reshape(-1, 3)
    return lm.planted_travel_cm(xyz, np.array([s[3] for s in samples], dtype=bool))


@pytest.mark.parametrize("special", [False, True], ids=["finite", "non-finite"])
def test_planted_travel_matches_header(driver, special):
    rng = random.Random(24 if not special else 25)
    sets = [_random_samples(rng, special) for _ in range(40)]
    lines = run(driver, [_planted_command(s) for s in sets])
    for samples, line in zip(sets, lines, strict=True):
        assert _python_planted(samples) == pytest.approx(float(line[0]), rel=1e-9, abs=1e-9)
    if special:
        assert sum(any(not math.isfinite(v) for s in x for v in s[:3]) for x in sets) >= 10


def test_planted_non_finite_case_matches_header(driver):
    """test_ue_locomotion_math.py:380: a nan height is neither floor nor planted, a nan x drops its steps."""
    planted = [
        (0, 0, math.nan, True),
        (1, 0, 10, True),
        (2, 0, 10, True),
        (math.nan, 0, 10, True),
        (4, 0, 10, True),
    ]
    (line,) = run(driver, [_planted_command(planted)])
    assert float(line[0]) == _python_planted(planted) == 1.0


def test_planted_slip_matches_header(driver):
    rng = random.Random(26)
    pairs = [(rng.uniform(0, 50), rng.uniform(0, 2)) for _ in range(30)] + [
        (rng.uniform(0, 50), rng.uniform(2, 500)) for _ in range(30)
    ]
    pairs += [(math.nan, 200.0), (30.0, math.inf), (math.inf, 200.0), (5.0, 1.0), (5.0, 0.99)]
    lines = run(driver, [f"slip {a!r} {b!r}" for a, b in pairs])
    for (a, b), line in zip(pairs, lines, strict=True):
        assert lm.planted_slip_cm_per_m(a, b) == pytest.approx(float(line[0]), rel=1e-9, abs=1e-9)


def test_scene_slip_uses_the_header_rule_per_foot(driver):
    """The fixture's two foot bones through the driver: 1.5 + 2.0 = 3.5 cm, as scene_planted_slip uses."""
    scene = lm.load_ticks(FIXTURE)
    commands = []
    for bone in lm.FOOT_BONES:
        xyz = scene.bones[bone]
        commands.append(
            _planted_command([(*p, g) for p, g in zip(xyz.tolist(), scene.on_ground.tolist(), strict=True)])
        )
    left, right = (float(v[0]) for v in run(driver, commands))
    assert (left, right) == (pytest.approx(1.5, rel=1e-12), pytest.approx(2.0, rel=1e-12))
    assert lm.scene_planted_slip(scene) == pytest.approx((left + right) / 0.63, rel=1e-9)
