"""The sRGB decode line of the basemap facade shader, pinned by value (R274 follow-up).

`golmok/materials.py` FACADE_HLSL turns the COLOR_0 wall tint (sRGB palette bytes / 255) into linear
colour with one line, `tintc = lerp(pow(...), tintc / 12.92, step(tintc, 0.04045));`. A substring
check cannot tell a swapped `lerp` or a broken `step` from the right line, so this file reads the line
out of the module source (ast - the module imports `unreal`, which plain Python does not have) and
evaluates that very text with a small evaluator for the three HLSL intrinsics it uses (lerp, pow,
step; float and float3), then compares the result with the sRGB transfer function (IEC 61966-2-1) on
byte values, around the 0.04045 knee and on the six wall colours of the tile builder's PALETTE.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MATERIALS = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok" / "materials.py"
BUILDINGS = REPO / "tools" / "golmok_tools" / "basemap" / "buildings.py"
TOKEN = re.compile(r"\s*(?:(\d+\.\d*|\.\d+|\d+)|([A-Za-z_]\w*)|(.))")


def _module_constant(path, name):
    """The value node assigned to `name` at the top of the module at `path` (no import)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = [
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign) and [getattr(t, "id", None) for t in node.targets] == [name]
    ]
    assert len(found) == 1, f"{path.name}: {len(found)} top-level assignments to {name}"
    return found[0]


def _hlsl_lines():
    node = _module_constant(MATERIALS, "FACADE_HLSL")
    assert isinstance(node, ast.Constant) and isinstance(node.value, str)
    return [line.strip() for line in node.value.splitlines() if line.strip()]


def _decode_expression():
    """The right-hand side of the one statement that assigns tintc after its declaration."""
    lines = _hlsl_lines()
    assigns = [i for i, line in enumerate(lines) if re.match(r"tintc\s*=", line)]
    assert len(assigns) == 1, f"FACADE_HLSL has {len(assigns)} decode lines (tintc = ...), want 1"
    i = assigns[0]
    assert lines[i - 1] == "float3 tintc = Tint.rgb;", "the decode line must follow the declaration"
    assert lines[i].endswith(";")
    assert "float3 wall = tintc * storeyVar;" in lines, "the wall colour must use the decoded tint"
    return lines[i].split("=", 1)[1].strip()[:-1]


def _vec(a, b, op):
    if isinstance(a, tuple) or isinstance(b, tuple):
        n = len(a) if isinstance(a, tuple) else len(b)
        a = a if isinstance(a, tuple) else (a,) * n
        b = b if isinstance(b, tuple) else (b,) * n
        return tuple(op(x, y) for x, y in zip(a, b, strict=True))
    return op(a, b)


def _lerp(x, y, s):  # HLSL lerp(x, y, s) = x + s * (y - x)
    return _vec(x, _vec(s, _vec(y, x, lambda p, q: p - q), lambda p, q: p * q), lambda p, q: p + q)


def _pow(x, y):  # HLSL pow(x, y) = x ** y
    return _vec(x, y, lambda p, q: p**q)


def _step(y, x):  # HLSL step(y, x) = 1 if x >= y else 0
    return _vec(y, x, lambda p, q: 1.0 if q >= p else 0.0)


INTRINSICS = {"lerp": _lerp, "pow": _pow, "step": _step}


def evaluate(expr, tintc):
    """Evaluate an HLSL expression over +, -, *, /, parentheses, numbers, `tintc` and INTRINSICS."""
    tokens = []
    for number, name, other in TOKEN.findall(expr):
        if number:
            tokens.append(("num", float(number)))
        elif name:
            tokens.append(("name", name))
        elif other.strip():
            tokens.append(("op", other))
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else ("end", None)

    def take(kind, value=None):
        nonlocal pos
        tok = peek()
        if tok[0] != kind or (value is not None and tok[1] != value):
            raise ValueError(f"expected {value or kind} at token {pos} of {expr!r}, got {tok}")
        pos += 1
        return tok[1]

    def sum_():
        value = product()
        while peek() in (("op", "+"), ("op", "-")):
            op = take("op")
            right = product()
            value = _vec(value, right, (lambda p, q: p + q) if op == "+" else (lambda p, q: p - q))
        return value

    def product():
        value = unary()
        while peek() in (("op", "*"), ("op", "/")):
            op = take("op")
            right = unary()
            value = _vec(value, right, (lambda p, q: p * q) if op == "*" else (lambda p, q: p / q))
        return value

    def unary():
        if peek() == ("op", "-"):
            take("op", "-")
            return _vec(0.0, unary(), lambda p, q: p - q)
        return atom()

    def atom():
        kind, value = peek()
        if kind == "num":
            return take("num")
        if kind == "op" and value == "(":
            take("op", "(")
            inner = sum_()
            take("op", ")")
            return inner
        name = take("name")
        if name == "tintc":
            return tintc
        if name not in INTRINSICS:
            raise ValueError(f"unknown name {name!r} in {expr!r}")
        take("op", "(")
        args = [sum_()]
        while peek() == ("op", ","):
            take("op", ",")
            args.append(sum_())
        take("op", ")")
        return INTRINSICS[name](*args)

    result = sum_()
    if pos != len(tokens):
        raise ValueError(f"trailing tokens in {expr!r}: {tokens[pos:]}")
    return result


def srgb_to_linear(c):
    """IEC 61966-2-1 sRGB electro-optical transfer function, written independently of the shader."""
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _palette():
    node = _module_constant(BUILDINGS, "PALETTE")
    assert isinstance(node, ast.Call) and node.args, "PALETTE = np.array([...])"
    rows = ast.literal_eval(node.args[0])
    assert len(rows) == 6 and all(len(r) == 3 and all(0 <= v <= 255 for v in r) for r in rows)
    return [tuple(float(v) for v in r) for r in rows]


def test_evaluator_reads_the_three_intrinsics_like_hlsl():
    assert evaluate("lerp(2.0, 10.0, 0.25)", 0.0) == pytest.approx(4.0)
    assert evaluate("step(0.5, tintc)", 0.5) == 1.0 and evaluate("step(0.5, tintc)", 0.49) == 0.0
    assert evaluate("step(tintc, 0.5)", 0.6) == 0.0 and evaluate("step(tintc, 0.5)", 0.5) == 1.0
    assert evaluate("pow(tintc, 2.0) - 1 / 4", 0.5) == pytest.approx(0.0)
    assert evaluate("-(tintc + 1) * 2", (1.0, 2.0, 3.0)) == pytest.approx((-4.0, -6.0, -8.0))
    for bad in ("saturate(tintc)", "tintc +", "Tint.rgb"):
        with pytest.raises(ValueError):
            evaluate(bad, 0.5)


def test_decode_is_the_srgb_curve_on_every_byte_and_near_the_knee():
    expr = _decode_expression()
    knee = [0.04045 + d for d in (-1e-3, -1e-4, -1e-6, 0.0, 1e-6, 1e-4, 1e-3)]
    for c in [b / 255 for b in range(256)] + knee + [0.0402, 0.0404, 0.0405, 0.041]:
        assert evaluate(expr, c) == pytest.approx(srgb_to_linear(c), rel=1e-12, abs=1e-15), c


def test_decode_end_points_and_knee_continuity():
    expr = _decode_expression()
    assert evaluate(expr, 0.0) == 0.0
    assert evaluate(expr, 1.0) == pytest.approx(1.0, rel=1e-12)
    at = evaluate(expr, 0.04045)
    assert at == pytest.approx(0.04045 / 12.92, rel=1e-12)  # the knee itself takes the linear part
    # the two parts meet there (the standard's constants leave a 2.3e-9 step at the knee)
    assert evaluate(expr, 0.04045 + 1e-9) == pytest.approx(at, abs=1e-8)
    assert evaluate(expr, 0.04045 - 1e-9) == pytest.approx(at, abs=1e-8)
    values = [evaluate(expr, b / 255) for b in range(256)]
    assert all(a < b for a, b in zip(values, values[1:], strict=False)), "the decode must rise with the byte"


def test_decode_reference_values():
    # Linear values of single bytes, computed once from the sRGB definition (not by this file's code).
    expr = _decode_expression()
    table = {0: 0.0, 10: 0.0030353, 58: 0.0423114, 72: 0.0648033, 150: 0.3049874, 196: 0.5520114, 255: 1.0}
    for byte, linear in table.items():
        assert evaluate(expr, byte / 255) == pytest.approx(linear, abs=5e-7), byte


def test_decode_palette_wall_colours():
    expr = _decode_expression()
    palette = _palette()
    assert palette[0] == (150.0, 72.0, 58.0)  # red brick, the colour of the white-walls report
    brick = evaluate(expr, tuple(v / 255 for v in palette[0]))
    assert brick == pytest.approx((0.305, 0.0648, 0.0423), abs=5e-4)
    for row in palette:
        got = evaluate(expr, tuple(v / 255 for v in row))
        want = tuple(srgb_to_linear(v / 255) for v in row)
        assert got == pytest.approx(want, rel=1e-12, abs=1e-15), row
        assert all(g < v / 255 for g, v in zip(got, row, strict=True)), row  # decoding darkens mid tones
