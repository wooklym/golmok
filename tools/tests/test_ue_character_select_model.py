"""Play plan P7: cross-check UI/GolmokCharacterSelectModel.h (pure C++ character select model) in C++ CI.

The header has no Unreal dependency and no includes, so fixtures/ue/charselect_driver.cpp compiles it into a
small stdin/stdout driver with the flags of test_ue_map_model.py (-Wshadow -Wconversion on top of -Wall
-Wextra -Werror -pedantic). Every function is checked against a Python mirror written from the header's
comments, exhaustively over small lists:

- IsSelectable / FirstAvailable: count -1 to 7, every availability mask and a null array, index -2 to
  count + 1;
- InitialCursor: current entry, else default entry, else first available row, else -1;
- MoveCursor: count 0 to 7, every mask, cursor -2 to count + 1, step -2 to 2 (only the sign counts) - wraps at
  both ends, skips unavailable rows, a cursor that is not a row (and step 0 on an unavailable row) gives the
  first available row;
- VisibleWindow: count -1 to 9, screen rows -1 to 8, cursor and previous first -2 to count + 1 - rows are the
  smaller of the two, the window never runs past either end and keeps a cursor row inside with the least move;
- HandleEvent: count 0 to 4, every mask and a null array, open and closed, cursor -2 to count + 1, the five
  events and two unknown values, current and default index -1 to count;
- fixed tables written by hand (not from the mirror), and a walk through a six-entry roster whose last two
  entries are unavailable;
- J-48b (R272): the header states that Available points at Count flags, the driver refuses a Count of real
  flags above the 32 it holds, and every subprocess.run here has a time limit and fails with a message when a
  compiler or driver hangs (time_limit) instead of blocking the CI job.
Skipped when no C++ compiler is on PATH (the purity, contract and time limit checks still run).
"""

from __future__ import annotations

import ast
import contextlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from zone_util import REPO

# the driver includes "UI/GolmokCharacterSelectModel.h"
SOURCE_DIR = REPO / "unreal" / "Golmok" / "Source" / "Golmok"
HEADER = SOURCE_DIR / "UI" / "GolmokCharacterSelectModel.h"
DRIVER_SRC = Path(__file__).parent / "fixtures" / "ue" / "charselect_driver.cpp"
# Unreal / Windows macro names (AssertionMacros.h check / verify / ensure, Platform.h TEXT, CoreMiscDefines.h
# INDEX_NONE, Windows min / max) stay out of the code.
MACRO_NAMES = ("INDEX_NONE", "check", "verify", "ensure", "TEXT", "min", "max")
OPEN, UP, DOWN, CONFIRM, CANCEL = range(5)
EVENTS = (OPEN, UP, DOWN, CONFIRM, CANCEL, -1, 5)
NULL = -1  # the driver's mask for a null Available pointer
DRIVER_MAX_ROWS = 32  # MaxRows in the driver: the flags it holds
COMPILE_TIMEOUT = 120  # seconds
RUN_TIMEOUT = 60  # seconds; one driver run of the largest test takes well under a second


@contextlib.contextmanager
def time_limit(what: str):
    """Turn a subprocess.run timeout into a test failure that says what hung."""
    try:
        yield
    except subprocess.TimeoutExpired as e:
        pytest.fail(f"{what} did not finish within {e.timeout} s: {e.cmd}", pytrace=False)


@pytest.fixture(scope="module")
def driver(tmp_path_factory) -> Path:
    compiler = next((p for name in ("g++", "clang++", "c++") if (p := shutil.which(name))), None)
    if not compiler:
        pytest.skip("no g++/clang++ on PATH")
    exe = tmp_path_factory.mktemp("charselect") / ("driver.exe" if sys.platform == "win32" else "driver")
    cmd = [
        compiler,
        "-std=c++17",
        "-O1",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-pedantic",
        "-Wshadow",
        "-Wconversion",
        f"-I{SOURCE_DIR}",
        str(DRIVER_SRC),
        "-o",
        str(exe),
    ]
    with time_limit("compiling the driver"):
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=COMPILE_TIMEOUT)
    assert res.returncode == 0 and not res.stderr.strip(), res.stdout + res.stderr
    return exe


def run_text(driver: Path, lines: list[str]) -> list[str]:
    with time_limit("the driver"):
        out = subprocess.run(
            [str(driver)],
            input="\n".join(lines) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=RUN_TIMEOUT,
        ).stdout
    assert len(out.splitlines()) == len(lines)
    return out.splitlines()


def run(driver: Path, lines: list[str]) -> list[list[int]]:
    return [[int(v) for v in line.split()] for line in run_text(driver, lines)]


def masks(count: int) -> list[int]:
    """Every availability mask of count rows, then the null array."""
    return [*range(1 << max(count, 0)), NULL]


def flags(count: int, mask: int) -> list[bool]:
    return [False] * max(count, 0) if mask == NULL else [bool(mask >> i & 1) for i in range(max(count, 0))]


# ---- Python mirror (from the header's comments) ----------------------------------------------------------


def m_selectable(avail: list[bool], index: int) -> bool:
    return 0 <= index < len(avail) and avail[index]


def m_first(avail: list[bool]) -> int:
    return next((i for i, a in enumerate(avail) if a), -1)


def m_initial(avail: list[bool], current: int, default: int) -> int:
    for i in (current, default):
        if m_selectable(avail, i):
            return i
    return m_first(avail)


def m_move(avail: list[bool], cursor: int, step: int) -> int:
    n = len(avail)
    if not 0 <= cursor < n or (step == 0 and not avail[cursor]):
        return m_first(avail)
    if step == 0:
        return cursor
    d = 1 if step > 0 else -1
    for k in range(1, n + 1):
        i = (cursor + d * k) % n
        if avail[i]:
            return i
    return -1


def m_window(count: int, max_rows: int, cursor: int, prev: int) -> tuple[int, int]:
    rows = min(count, max_rows)
    if rows <= 0:
        return 0, 0
    first = min(max(prev, 0), count - rows)
    if 0 <= cursor < count:
        if cursor < first:
            first = cursor
        elif cursor >= first + rows:
            first = cursor - rows + 1
    return first, rows


def m_event(avail, is_open, cursor, event, current, default) -> tuple[int, int, int]:
    if event == OPEN:
        return (1, cursor, -1) if is_open else (1, m_initial(avail, current, default), -1)
    if not is_open:
        return 0, cursor, -1
    if event in (UP, DOWN):
        return 1, m_move(avail, cursor, -1 if event == UP else 1), -1
    if event == CONFIRM:
        return (0, cursor, cursor) if m_selectable(avail, cursor) else (1, cursor, -1)
    if event == CANCEL:
        return 0, cursor, -1
    return 1, cursor, -1


# ---- purity ------------------------------------------------------------------------------------------------


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def test_header_is_pure():
    text = HEADER.read_text(encoding="utf-8")
    assert text.lstrip().startswith("#pragma once")
    assert re.findall(r"^\s*#\s*include\b", text, re.M) == []
    code = strip_comments(text)
    # one named namespace, no anonymous one
    assert re.findall(r"\bnamespace\s+(\w*)\s*\{", code) == ["GolmokCharacterSelectModel"]
    for banned in (
        "CoreMinimal",
        "UCLASS",
        "USTRUCT",
        "UENUM",
        "UE_LOG",
        "FString",
        "TArray",
        "std::",
        "printf",
        "using namespace",
        "new ",
        "malloc",
        "static ",
    ):
        assert banned not in code, banned
    assert [name for name in MACRO_NAMES if re.search(rf"\b{name}\b", code)] == []
    # every namespace-scope declaration is inline (header-only, one definition in the unity build) or a type
    tops = re.findall(r"^\t(?=[A-Za-z])(\S+ ?\S*)", code, re.M)
    assert tops and all(t.startswith(("inline ", "struct ", "enum class")) for t in tops), tops


def test_header_states_the_flag_contract():
    # R272: the header cannot check the length of Available; its comment is the contract that the screen (P8)
    # and the driver keep
    text = HEADER.read_text(encoding="utf-8")
    assert "Available points at Count flags; it may be\n// nullptr, and then no row is available." in text


# ---- time limits (J-48b, R272) -----------------------------------------------------------------------------


def test_a_hung_subprocess_fails_with_a_message():
    sleeper = [sys.executable, "-c", "import time; time.sleep(30)"]
    with pytest.raises(pytest.fail.Exception, match=r"^a sleeper did not finish within 0\.5 s: \["):
        with time_limit("a sleeper"):
            subprocess.run(sleeper, capture_output=True, timeout=0.5)


def test_every_subprocess_call_has_a_time_limit():
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))

    def runs(node: ast.AST) -> set[ast.Call]:
        return {
            n for n in ast.walk(node) if isinstance(n, ast.Call) and ast.unparse(n.func) == "subprocess.run"
        }

    def limited(node: ast.With) -> bool:
        return any(
            isinstance(i.context_expr, ast.Call) and ast.unparse(i.context_expr.func) == "time_limit"
            for i in node.items
        )

    calls = runs(tree)
    assert len(calls) == 3  # the compiler, the driver, the sleeper above
    for call in calls:
        [limit] = [k.value for k in call.keywords if k.arg == "timeout"]
        value = limit.value if isinstance(limit, ast.Constant) else globals()[ast.unparse(limit)]
        assert isinstance(value, (int, float)) and 0 < value <= COMPILE_TIMEOUT, ast.unparse(call)
    inside = set().union(*(runs(w) for w in ast.walk(tree) if isinstance(w, ast.With) and limited(w)))
    assert inside == calls


# ---- exhaustive cross-checks -------------------------------------------------------------------------------


def test_selectable_and_first_available_match_mirror(driver):
    lines, want = [], []
    for count in range(-1, 8):
        for mask in masks(count):
            avail = flags(count, mask)
            lines.append(f"first {count} {mask}")
            want.append([m_first(avail)])
            for index in range(-2, max(count, 0) + 2):
                lines.append(f"sel {count} {mask} {index}")
                want.append([int(m_selectable(avail, index))])
    assert run(driver, lines) == want


def test_initial_cursor_matches_mirror(driver):
    lines, want = [], []
    for count in range(8):
        for mask in masks(count):
            avail = flags(count, mask)
            for current in range(-2, count + 2):
                for default in range(-2, count + 2):
                    lines.append(f"init {count} {mask} {current} {default}")
                    want.append([m_initial(avail, current, default)])
    assert len(lines) == 26598
    assert run(driver, lines) == want


def test_move_cursor_matches_mirror(driver):
    lines, want = [], []
    for count in range(8):
        for mask in masks(count):
            avail = flags(count, mask)
            for cursor in range(-2, count + 2):
                for step in (-2, -1, 0, 1, 2):
                    lines.append(f"move {count} {mask} {cursor} {step}")
                    want.append([m_move(avail, cursor, step)])
    assert len(lines) == 13090
    assert run(driver, lines) == want


def test_visible_window_matches_mirror(driver):
    lines, want = [], []
    for count in range(-1, 10):
        for max_rows in range(-1, 9):
            for cursor in range(-2, max(count, 0) + 2):
                for prev in range(-2, max(count, 0) + 2):
                    lines.append(f"win {count} {max_rows} {cursor} {prev}")
                    want.append(list(m_window(count, max_rows, cursor, prev)))
    assert run(driver, lines) == want


def test_handle_event_matches_mirror(driver):
    lines, want = [], []
    for count in range(5):
        for mask in masks(count):
            avail = flags(count, mask)
            for is_open in (0, 1):
                for cursor in range(-2, count + 2):
                    for event in EVENTS:
                        for current in range(-1, count + 1):
                            for default in range(-1, count + 1):
                                line = f"{count} {mask} {is_open} {cursor} {event} {current} {default}"
                                lines.append(f"event {line}")
                                want.append(list(m_event(avail, is_open, cursor, event, current, default)))
    assert len(lines) == 99652
    assert run(driver, lines) == want


# ---- fixed tables (written by hand) ------------------------------------------------------------------------


def test_driver_refuses_more_flags_than_it_holds(driver):
    assert f"constexpr int MaxRows = {DRIVER_MAX_ROWS};" in DRIVER_SRC.read_text(encoding="utf-8")
    over = DRIVER_MAX_ROWS + 1
    cases = [
        (f"first {over} 0", "refused count"),  # every flag command with more real flags than the driver holds
        (f"sel {over} 1 0", "refused count"),
        (f"init {over} 1 0 0", "refused count"),
        (f"move {over} 1 0 1", "refused count"),
        (f"event {over} 1 0 -1 0 0 0", "refused count"),
        (f"first {over} {NULL}", "-1"),  # a null array holds no flags: any Count runs
        (f"event {over} {NULL} 0 -1 0 0 0", "1 -1 -1"),
        (f"win {over} 4 32 0", "29 4"),  # no flags at all
        (f"first {DRIVER_MAX_ROWS} 0", "-1"),  # all the flags the driver holds
        (f"sel {DRIVER_MAX_ROWS} {1 << 30} 30", "1"),
        (f"move {DRIVER_MAX_ROWS} {1 << 30 | 1} 30 1", "0"),  # reads row 31, wraps to row 0
        ("first 0 5", "-1"),  # Count 0: no rows
        ("sel 0 5 0", "0"),
        ("event 0 5 0 -1 0 0 0", "1 -1 -1"),
        ("bogus 1", "unknown"),
    ]
    assert run_text(driver, [c for c, _ in cases]) == [w for _, w in cases]


def test_move_wraps_and_skips_unavailable_rows(driver):
    # six rows, rows 2 and 5 unavailable (mask 0b011011)
    cases = [
        ("0 1", 1),
        ("1 1", 3),
        ("3 1", 4),
        ("4 1", 0),
        ("0 -1", 4),
        ("4 -1", 3),
        ("3 -1", 1),
        ("2 1", 3),  # an unavailable cursor row moves from where it is
        ("2 -1", 1),
        ("5 1", 0),
        ("5 -1", 4),
        ("2 0", 0),  # step 0 on an unavailable row: first available
        ("3 0", 3),
        ("6 -1", 0),  # not a row: first available
        ("-1 1", 0),
        ("1 7", 3),  # only the sign counts
        ("1 -9", 0),
    ]
    got = run(driver, [f"move 6 27 {c}" for c, _ in cases])
    assert got == [[w] for _, w in cases]
    # the only available row moves onto itself; none available gives -1
    lines = ["move 6 8 3 1", "move 6 8 3 -1", "move 6 0 3 1", "move 6 -1 3 1", "move 0 0 0 1"]
    assert run(driver, lines) == [[3], [3], [-1], [-1], [-1]]


def test_initial_cursor_order(driver):
    cases = [
        ("63 2 0", 2),  # current available
        ("59 2 0", 0),  # current unavailable: default
        ("58 2 0", 1),  # both unavailable: first available
        ("58 -1 -1", 1),
        ("0 2 0", -1),  # nothing available
        ("63 6 7", 0),  # indices that are not rows
    ]
    assert run(driver, [f"init 6 {c}" for c, _ in cases]) == [[w] for _, w in cases]


def test_visible_window_table(driver):
    cases = [
        ("10 4 0 0", (0, 4)),
        ("10 4 3 0", (0, 4)),
        ("10 4 4 0", (1, 4)),  # one row down: the least move
        ("10 4 9 1", (6, 4)),
        ("10 4 5 6", (5, 4)),  # one row up
        ("10 4 9 99", (6, 4)),  # clamped at the end
        ("10 4 0 -5", (0, 4)),  # clamped at the start
        ("10 4 -1 3", (3, 4)),  # no cursor: the clamped previous window
        ("3 8 2 5", (0, 3)),  # the list fits: always from row 0
        ("10 0 5 2", (0, 0)),
        ("0 8 0 0", (0, 0)),
        ("-3 8 0 0", (0, 0)),
    ]
    assert run(driver, [f"win {c}" for c, _ in cases]) == [list(w) for _, w in cases]


def test_handle_event_table(driver):
    # six rows, rows 4 and 5 unavailable (mask 0b001111); current entry 1, default entry 0
    cases = [
        ("0 -1 0", (1, 1, -1)),  # Open: the current entry
        ("1 3 0", (1, 3, -1)),  # Open on an open screen changes nothing
        ("1 3 2", (1, 0, -1)),  # Down wraps past the two unavailable rows
        ("1 0 1", (1, 3, -1)),  # Up wraps to the last available row
        ("1 2 3", (0, 2, 2)),  # Confirm applies the cursor row and closes
        ("1 1 3", (0, 1, 1)),  # also the current entry
        ("1 4 3", (1, 4, -1)),  # Confirm on an unavailable row changes nothing
        ("1 -1 3", (1, -1, -1)),
        ("1 2 4", (0, 2, -1)),  # Cancel closes and applies nothing
        ("0 2 1", (0, 2, -1)),  # a closed screen ignores Up, Down, Confirm and Cancel
        ("0 2 2", (0, 2, -1)),
        ("0 2 3", (0, 2, -1)),
        ("0 2 4", (0, 2, -1)),
        ("1 2 9", (1, 2, -1)),  # an unknown event value
    ]
    got = run(driver, [f"event 6 15 {c} 1 0" for c, _ in cases])
    assert got == [list(w) for _, w in cases]
    # current entry unavailable: Open falls back to the default entry, then to the first available row
    assert run(driver, ["event 6 15 0 -1 0 5 2", "event 6 14 0 -1 0 5 0", "event 6 0 0 -1 0 1 0"]) == [
        [1, 2, -1],
        [1, 1, -1],
        [1, -1, -1],
    ]


def test_roster_walk(driver):
    """Six entries (manny, quinn, proxy135, proxy110, manny_gasp, uefn_gasp), the two GASP entries
    unavailable, current entry manny (0), default manny: open, walk down once around, pick proxy110, open
    again, cancel."""
    is_open, cursor, applied = 0, -1, []
    seq = [OPEN, DOWN, DOWN, DOWN, DOWN, UP, CONFIRM, OPEN, DOWN, CANCEL, DOWN, CONFIRM]
    cursors = []
    current = 0
    for event in seq:
        [[is_open, cursor, apply]] = run(driver, [f"event 6 15 {is_open} {cursor} {event} {current} 0"])
        cursors.append(cursor)
        if apply >= 0:
            applied.append(apply)
            current = apply
    assert cursors == [0, 1, 2, 3, 0, 3, 3, 3, 0, 0, 0, 0]
    assert applied == [3]
    assert is_open == 0
