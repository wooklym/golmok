"""golmok-align --poses-format colmap: COLMAP images.txt camera centres (J-38, Mac path D-023; J-45/J-45b)."""

import contextlib
import json
import math
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pytest

from golmok_tools.align import poses
from golmok_tools.align.cli import build_parser, main

HEADER = (
    "# Image list with two lines of data per image:\n"
    "#   IMAGE_ID, QW, QX, QY, QZ, TX, TY, TZ, CAMERA_ID, NAME\n"
    "#   POINTS2D[] as (X, Y, POINT3D_ID)\n"
    "# (no image count line here: J-45 checks COLMAP's count line in its own tests)\n"
)
COUNT = "# Number of images: {}, mean observations per image: 1.5\n"  # COLMAP 4.x wording
ID_HINT = "(a POINTS2D line read as an image header?)"
PTS_HINT = "(an image header without its POINTS2D line?)"
COUNT_HINT = "(a truncated or edited file?)"


def random_rotation(rng):
    """Uniform-ish proper rotation from QR (independent of the parser's quaternion formula)."""
    q, r = np.linalg.qr(rng.normal(size=(3, 3)))
    q = q @ np.diag(np.sign(np.diag(r)))
    if np.linalg.det(q) < 0:
        q[:, 0] *= -1
    return q


def rot_to_quat_wxyz(m):
    """Shepperd's method: rotation matrix -> Hamilton quaternion (w, x, y, z), w >= 0."""
    tr = np.trace(m)
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        q = [0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s]
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = [(m[2, 1] - m[1, 2]) / s, 0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s]
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = [(m[0, 2] - m[2, 0]) / s, (m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s]
    else:
        s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = [(m[1, 0] - m[0, 1]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s]
    q = np.array(q)
    return q if q[0] >= 0 else -q


def image_line(image_id, centre, rot_w2c, name, sign=1.0, qscale=1.0):
    """One COLMAP header line for a camera at centre with world-to-camera rotation rot_w2c."""
    q = sign * qscale * rot_to_quat_wxyz(rot_w2c)
    t = -rot_w2c @ centre
    vals = " ".join(repr(float(v)) for v in (*q, *t))
    return f"{image_id} {vals} 1 {name}"


def sim3_scene(n=12, seed=7):
    """Known centres: a Sim3 (scale 2.5, yaw 35 deg, far translation) of a random point set."""
    rng = np.random.default_rng(seed)
    base = rng.uniform(-10, 10, (n, 3))
    c, s = math.cos(math.radians(35)), math.sin(math.radians(35))
    yaw = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
    centres = 2.5 * base @ yaw.T + np.array([1234.5, -876.25, 42.0])
    rots = [random_rotation(rng) for _ in range(n)]
    return centres, rots


def test_quaternion_order_and_hamilton_convention():
    # 90 deg about +z, scalar first: x axis -> y axis
    h = math.sqrt(0.5)
    r = poses._quat_wxyz_to_rot(h, 0.0, 0.0, h)
    assert np.allclose(r, [[0, -1, 0], [1, 0, 0], [0, 0, 1]], atol=1e-12)


def test_centre_is_minus_r_transpose_t(tmp_path):
    # world-to-camera R = Rz(90), camera centre C = (1, 2, 3): t = -R C = (2, -1, -3)
    h = math.sqrt(0.5)
    (tmp_path / "images.txt").write_text(
        HEADER + f"1 {h} 0 0 {h} 2.0 -1.0 -3.0 1 a.jpg\n\n", encoding="utf-8"
    )
    (got,) = poses.read_colmap_images_txt(tmp_path / "images.txt")
    assert got.name == "a.jpg"
    assert np.allclose(got.position, [1.0, 2.0, 3.0], atol=1e-12)


def test_sim3_scene_centres_recovered_with_both_quaternion_signs(tmp_path):
    centres, rots = sim3_scene()
    body = []
    for i, (c, r) in enumerate(zip(centres, rots, strict=True)):
        body.append(image_line(i + 1, c, r, f"DJI_{i:04d}.JPG", sign=-1.0 if i % 2 else 1.0))
        body.append("" if i % 3 else "10.5 20.25 -1 30.0 40.0 7")  # empty and non-empty POINTS2D lines
    (tmp_path / "images.txt").write_text(HEADER + "\n".join(body) + "\n\n\n", encoding="utf-8")
    got = poses.read_colmap_images_txt(tmp_path / "images.txt")
    assert [p.name for p in got] == [f"DJI_{i:04d}.JPG" for i in range(len(centres))]
    err = max(float(np.abs(p.position - c).max()) for p, c in zip(got, centres, strict=True))
    assert err < 1e-9


def test_objcap_writer_layout_header_then_empty_line(tmp_path):
    # tools/mac/objcap Colmap.swift writes "...NAME\n\n" for every image (no keypoints)
    centres, rots = sim3_scene(n=4, seed=11)
    text = HEADER + "".join(
        image_line(i + 1, c, r, f"IMG_{i}.HEIC") + "\n\n"
        for i, (c, r) in enumerate(zip(centres, rots, strict=True))
    )
    (tmp_path / "images.txt").write_text(text, encoding="utf-8")
    got = poses.read_colmap_images_txt(tmp_path / "images.txt")
    assert len(got) == 4
    assert np.allclose(np.array([p.position for p in got]), centres, atol=1e-9)


def test_non_unit_quaternion_is_normalised(tmp_path):
    centres, rots = sim3_scene(n=3, seed=5)
    body = [
        image_line(i + 1, c, r, f"n{i}.png", qscale=3.7) + "\n"
        for i, (c, r) in enumerate(zip(centres, rots, strict=True))
    ]
    (tmp_path / "images.txt").write_text("".join(f"{b}\n" for b in body), encoding="utf-8")
    got = poses.read_colmap_images_txt(tmp_path / "images.txt")
    assert np.allclose(np.array([p.position for p in got]), centres, atol=1e-9)


def test_name_with_subfolder_and_space_joins_to_gps_stem(tmp_path):
    centres, rots = sim3_scene(n=2, seed=3)
    text = HEADER + image_line(1, centres[0], rots[0], "sub/DJI_0352.JPG") + "\n\n"
    text += image_line(2, centres[1], rots[1], "my photo 2.JPG") + "\n1 2 -1\n"
    (tmp_path / "images.txt").write_text(text, encoding="utf-8")
    got = poses.read_colmap_images_txt(tmp_path / "images.txt")
    assert [p.name for p in got] == ["sub/DJI_0352.JPG", "my photo 2.JPG"]
    fixes = [
        poses.GpsFix("DJI_0352.jpg", 46.9, 12.0, 1645.0),
        poses.GpsFix("my photo 2.jpg", 46.9, 12.0, None),
    ]
    assert [p.name for p, _ in poses.join(got, fixes)] == ["sub/DJI_0352.JPG", "my photo 2.JPG"]


def test_malformed_header_reports_line_number(tmp_path):
    centres, rots = sim3_scene(n=1, seed=2)
    text = HEADER + image_line(1, centres[0], rots[0], "a.jpg") + "\n\n" + "2 1 0 0 0 0 0 0 1\n\n"
    (tmp_path / "images.txt").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match=r"images\.txt:7: image header needs 10 fields .*got 9"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


def test_zero_quaternion_reports_line_number(tmp_path):
    (tmp_path / "images.txt").write_text(HEADER + "1 0 0 0 0 1 2 3 1 z.jpg\n\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"images\.txt:5: quaternion norm 0\.0 is not usable"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


def test_model_folder_text_and_binary_only(tmp_path):
    model = tmp_path / "aligned_txt"
    model.mkdir()
    (model / "images.txt").write_text(HEADER, encoding="utf-8")
    assert poses.colmap_images_path(model) == model / "images.txt"
    assert poses.colmap_images_path(model / "images.txt") == model / "images.txt"
    binonly = tmp_path / "aligned"
    binonly.mkdir()
    (binonly / "images.bin").write_bytes(b"\0")
    with pytest.raises(
        ValueError, match=r"images\.bin but no images\.txt.*colmap model_converter --input_path"
    ):
        poses.colmap_images_path(binonly)
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ValueError, match=r"has no images\.txt"):
        poses.colmap_images_path(empty)


def test_non_finite_centre_reports_line_number(tmp_path):
    (tmp_path / "images.txt").write_text(HEADER + "1 1 0 0 0 inf 2 3 1 f.jpg\n\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"images\.txt:5: camera centre is not finite"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


def test_folder_with_text_and_binary_uses_the_text_model(tmp_path):
    model = tmp_path / "aligned"
    model.mkdir()
    (model / "images.txt").write_text(HEADER, encoding="utf-8")
    (model / "images.bin").write_bytes(b"\0")
    assert poses.colmap_images_path(model) == model / "images.txt"


def test_colmap_count_line_that_matches_is_accepted(tmp_path):
    centres, rots = sim3_scene(n=3, seed=13)
    body = "".join(
        image_line(i + 1, c, r, f"c{i}.jpg") + "\n1 2 -1\n"
        for i, (c, r) in enumerate(zip(centres, rots, strict=True))
    )
    (tmp_path / "images.txt").write_text(HEADER + COUNT.format(3) + body, encoding="utf-8")
    got = poses.read_colmap_images_txt(tmp_path / "images.txt")
    assert [p.name for p in got] == ["c0.jpg", "c1.jpg", "c2.jpg"]


def test_truncated_file_is_caught_by_the_count_line(tmp_path):
    centres, rots = sim3_scene(n=2, seed=13)
    body = "".join(
        image_line(i + 1, c, r, f"c{i}.jpg") + "\n\n"
        for i, (c, r) in enumerate(zip(centres, rots, strict=True))
    )
    (tmp_path / "images.txt").write_text(HEADER + COUNT.format(3) + body, encoding="utf-8")
    with pytest.raises(
        ValueError, match=r"images\.txt: the header says 3 images but 2 were read \(a truncated or edited"
    ):
        poses.read_colmap_images_txt(tmp_path / "images.txt")
    (tmp_path / "images.txt").write_text(HEADER + COUNT.format(1) + body, encoding="utf-8")  # fewer, too
    with pytest.raises(ValueError, match=r"the header says 1 images but 2 were read"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")
    (tmp_path / "images.txt").write_text(HEADER + body, encoding="utf-8")  # no count line: not caught
    assert len(poses.read_colmap_images_txt(tmp_path / "images.txt")) == 2


def test_header_without_points2d_line_is_refused(tmp_path):
    # image 2 lost its POINTS2D line, so image 3's header (10 fields) sits where a POINTS2D line belongs
    centres, rots = sim3_scene(n=3, seed=13)
    lines = [image_line(i + 1, c, r, f"c{i}.jpg") for i, (c, r) in enumerate(zip(centres, rots, strict=True))]
    body = lines[0] + "\n\n" + lines[1] + "\n" + lines[2] + "\n\n"
    (tmp_path / "images.txt").write_text(HEADER + body, encoding="utf-8")
    msg = f"images.txt:8: POINTS2D line has 10 values, not X Y POINT3D_ID triples {PTS_HINT}"
    with pytest.raises(ValueError, match=re.escape(msg) + "$"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


@pytest.mark.parametrize("values", ["1", "1 2 -1 3", "1 2 -1 3 4"], ids=["1", "4", "5"])
def test_points2d_value_count_must_be_a_multiple_of_three(tmp_path, values):
    text = HEADER + "1 1 0 0 0 0 0 0 1 a.jpg\n" + values + "\n"
    (tmp_path / "images.txt").write_text(text, encoding="utf-8")
    n = len(values.split())
    msg = f"images.txt:6: POINTS2D line has {n} values, not X Y POINT3D_ID triples {PTS_HINT}"
    with pytest.raises(ValueError, match=re.escape(msg) + "$"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


@pytest.mark.parametrize("end", ["", "\n"], ids=["no-newline", "newline"])
def test_header_on_the_last_line_counts_as_an_empty_points2d_line(tmp_path, end):
    text = HEADER + COUNT.format(2) + "1 1 0 0 0 0 0 0 1 a.jpg\n\n2 1 0 0 0 0 0 0 1 b.jpg" + end
    (tmp_path / "images.txt").write_text(text, encoding="utf-8")
    assert [p.name for p in poses.read_colmap_images_txt(tmp_path / "images.txt")] == ["a.jpg", "b.jpg"]


@pytest.mark.parametrize(
    "header,got",
    [
        ("10.5 20.25 -1 30.0 40.0 7 1.5 2.5 3 4.5 5.5 6", "'10.5' and '3'"),  # a POINTS2D line, 12 values
        ("1 1 0 0 0 0 0 0 cam a.jpg", "'1' and 'cam'"),
        ("-1 1 0 0 0 0 0 0 1 a.jpg", "'-1' and '1'"),
        ("+1 1 0 0 0 0 0 0 1 a.jpg", "'+1' and '1'"),
        ("1 1 0 0 0 0 0 0 -3 a.jpg", "'1' and '-3'"),
        ("\u0663 1 0 0 0 0 0 0 1 a.jpg", "'\u0663' and '1'"),  # ARABIC-INDIC DIGIT THREE: isdigit, not ASCII
        ("1 1 0 0 0 0 0 0 \u00b2 a.jpg", "'1' and '\u00b2'"),  # SUPERSCRIPT TWO: isdigit, not ASCII
    ],
    ids=["points2d-12", "camera-word", "minus", "plus", "camera-minus", "arabic-indic", "superscript"],
)
def test_non_integer_ids_are_refused(tmp_path, header, got):
    (tmp_path / "images.txt").write_text(HEADER + header + "\n\n", encoding="utf-8")
    msg = f"images.txt:5: IMAGE_ID and CAMERA_ID must be unsigned ASCII integers, got {got} {ID_HINT}"
    with pytest.raises(ValueError, match=re.escape(msg) + "$"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


def test_float_error_comes_before_the_id_check(tmp_path):
    # QX is not a number and CAMERA_ID is not an integer: the float message, as before J-45
    (tmp_path / "images.txt").write_text(HEADER + "x 1 y 0 0 0 0 0 cam a.jpg\n\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"images\.txt:5: could not convert string to float: 'y'$"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


def test_only_the_first_count_line_counts_and_zero_is_a_count(tmp_path):
    (tmp_path / "images.txt").write_text(HEADER + COUNT.format(0) + COUNT.format(5), encoding="utf-8")
    assert poses.read_colmap_images_txt(tmp_path / "images.txt") == []
    (tmp_path / "images.txt").write_text(
        HEADER + COUNT.format(12) + "1 1 0 0 0 0 0 0 1 a.jpg\n\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match=r"the header says 12 images but 1 were read"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


@pytest.fixture
def default_int_string_limit():
    # J-45h (R236): the 4300- and 4301-digit tests are about Python's default int string limit (4300 by
    # default since Python 3.11); PYTHONINTMAXSTRDIGITS or -X int_max_str_digits may set another one, so the
    # limit is 4300 for the duration of the test and is put back afterwards (pytest runs these tests in one
    # thread)
    old = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(4300)
    yield
    sys.set_int_max_str_digits(old)


@pytest.mark.usefixtures("default_int_string_limit")
@pytest.mark.parametrize(
    "count_line,images,says",
    [
        ("#Number of images:3\n", 2, 3),  # no spaces and no comma
        ("# Number of images: 120, mean observations per image: 1.5\n", 2, 120),  # three digits
        ("# Number of images: 3, mean observations per image: 1.5\n", 0, 3),  # no image at all
        ("# Number of images: 1234, mean observations per image: 1.5\n", 2, 1234),  # four digits
        ("#\tNumber of images:\t3\n", 2, 3),  # tabs
        ("#   Number of images:   3, mean observations per image: 1.5\n", 2, 3),  # several spaces
        ("# Number of images: 0, mean observations per image: 1.5\n", 1, 0),  # 0 is a count too
        ("# Number of images: 12349, mean observations per image: 1.5\n", 2, 12349),  # five digits, a 9
        ("# Number of images: 123459, mean observations per image: 1.5\n", 2, 123459),  # six digits
        ("   # Number of images: 3, mean observations per image: 1.5\n", 2, 3),  # indented
        ("# Number of images: 1234567, mean observations per image: 1.5\n", 2, 1234567),  # seven digits
        ("\t# Number of images: 3, mean observations per image: 1.5\n", 2, 3),  # tab-indented
        ("# Number of images: 18446744073709551616\n", 2, 2**64),  # twenty digits, past 64 bits
        ("# Number of images: 123456789012345678901\n", 2, 123456789012345678901),  # twenty-one digits
        ("#     Number of images: 3\n", 2, 3),  # five spaces after '#'
        ("# Number of images: " + "9" * 4300 + "\n", 2, "9" * 4300),  # the limit; text, no int() at import
    ],
    ids=[
        "no-spaces",
        "three-digits",
        "zero-images",
        "four-digits",
        "tabs",
        "spaces",
        "zero-count",
        "five-digits",
        "six-digits",
        "indented",
        "seven-digits",
        "tab-indented",
        "twenty-digits",
        "twenty-one-digits",
        "five-spaces-after-hash",
        "4300-digits",
    ],
)
def test_count_line_forms_and_a_file_without_images(tmp_path, count_line, images, says):
    body = "".join(f"{i + 1} 1 0 0 0 0 0 0 1 c{i}.jpg\n\n" for i in range(images))
    (tmp_path / "images.txt").write_text(HEADER + count_line + body, encoding="utf-8")
    msg = f"images.txt: the header says {says} images but {images} were read {COUNT_HINT}"
    with pytest.raises(ValueError, match=re.escape(msg) + "$"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


@pytest.mark.parametrize(
    "count_line",
    [
        "# Number of images: 3abc\n",
        "#\u00a0Number of images: 3\n",
        "# Number of images:\u00a03\n",
        "\u00a0# Number of images: 3\n",
        "# Number of images: 3.5\n",
        "#\u2003Number of images: 3\n",
        "# Number of images:\u30003\n",
        "\u202f# Number of images: 3\n",
        "#\u3000Number of images: 3\n",
        "#\u202fNumber of images: 3\n",
        "#\u2009Number of images: 3\n",
        "# Number of images:\u20033\n",
        "# Number of images:\u202f3\n",
        "\u2003# Number of images: 3\n",
        "\u3000# Number of images: 3\n",
        "# Number of images: 3_000\n",
    ],
    ids=[
        "text-after-digits",
        "no-break-space-after-hash",
        "no-break-space-after-colon",
        "no-break-space-indent",
        "decimal-point-after-digits",
        "em-space-after-hash",
        "ideographic-space-after-colon",
        "narrow-no-break-space-indent",
        "ideographic-space-after-hash",
        "narrow-no-break-space-after-hash",
        "thin-space-after-hash",
        "em-space-after-colon",
        "narrow-no-break-space-after-colon",
        "em-space-indent",
        "ideographic-space-indent",
        "underscore-after-digits",
    ],
)
def test_count_line_start_is_all_that_is_matched(tmp_path, count_line):
    # J-45e decision (R218): today's behaviour, kept and written in the docstring - text right after the
    # digits is not checked ('3.5' counts as 3), and the indent and the gaps after '#' and after the colon
    # may be Unicode whitespace (U+00A0 NO-BREAK SPACE at all three places; J-45f, R222: also U+2003 EM
    # SPACE after '#', U+3000 IDEOGRAPHIC SPACE after the colon and U+202F NARROW NO-BREAK SPACE as indent;
    # J-45g, R229: U+3000, U+202F and U+2009 THIN SPACE after '#', U+2003 and U+202F after the colon, U+2003
    # and U+3000 as indent, and '3_000' counts as 3 because the digits stop at the underscore)
    body = "1 1 0 0 0 0 0 0 1 a.jpg\n\n2 1 0 0 0 0 0 0 1 b.jpg\n\n"
    (tmp_path / "images.txt").write_text(HEADER + count_line + body, encoding="utf-8")
    msg = f"images.txt: the header says 3 images but 2 were read {COUNT_HINT}"
    with pytest.raises(ValueError, match=re.escape(msg) + "$"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


def test_count_phrase_later_in_a_comment_is_not_a_count_line(tmp_path):
    text = HEADER + "# copied from another model: # Number of images: 9\n" + "1 1 0 0 0 0 0 0 1 a.jpg\n\n"
    (tmp_path / "images.txt").write_text(text, encoding="utf-8")
    assert [p.name for p in poses.read_colmap_images_txt(tmp_path / "images.txt")] == ["a.jpg"]


def test_four_digit_count_line_that_matches_is_accepted(tmp_path):
    body = "".join(f"{i + 1} 1 0 0 0 0 0 0 1 c{i}.jpg\n\n" for i in range(1000))
    (tmp_path / "images.txt").write_text(HEADER + COUNT.format(1000) + body, encoding="utf-8")
    got = poses.read_colmap_images_txt(tmp_path / "images.txt")
    assert len(got) == 1000
    assert got[-1].name == "c999.jpg"


def test_count_line_after_the_first_image_still_counts(tmp_path):
    text = HEADER + "1 1 0 0 0 0 0 0 1 a.jpg\n\n" + COUNT.format(3) + "2 1 0 0 0 0 0 0 1 b.jpg\n\n"
    (tmp_path / "images.txt").write_text(text, encoding="utf-8")
    msg = f"images.txt: the header says 3 images but 2 were read {COUNT_HINT}"
    with pytest.raises(ValueError, match=re.escape(msg) + "$"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


@pytest.mark.parametrize(
    "before,after,says",
    [(2, 1, 5), (3, 0, 4), (1000, 0, 1001)],
    ids=["after-second-image", "end-of-file", "after-1000-images"],
)
def test_count_line_later_in_the_file_still_counts(tmp_path, before, after, says):
    # "at any header position": after the second image, after the last one, and after 1000 images
    images = [f"{i + 1} 1 0 0 0 0 0 0 1 c{i}.jpg\n\n" for i in range(before + after)]
    text = HEADER + "".join(images[:before]) + COUNT.format(says) + "".join(images[before:])
    (tmp_path / "images.txt").write_text(text, encoding="utf-8")
    msg = f"images.txt: the header says {says} images but {before + after} were read {COUNT_HINT}"
    with pytest.raises(ValueError, match=re.escape(msg) + "$"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


def test_count_in_non_ascii_digits_is_not_a_count_line(tmp_path):
    # ARABIC-INDIC DIGIT THREE: COLMAP writes ASCII digits, so this is an ordinary comment
    text = HEADER + "# Number of images: ٣\n" + "1 1 0 0 0 0 0 0 1 a.jpg\n\n2 1 0 0 0 0 0 0 1 b.jpg\n\n"
    (tmp_path / "images.txt").write_text(text, encoding="utf-8")
    assert [p.name for p in poses.read_colmap_images_txt(tmp_path / "images.txt")] == ["a.jpg", "b.jpg"]


@pytest.mark.parametrize(
    "line",
    [
        "# Number of images: ３\n",
        "# number of images: 3\n",
        "# NUMBER OF IMAGES: 3\n",
        "# Number of IMAGES: 3\n",
        "# Number of images 3\n",
        "# Number of images= 3\n",
        "# Number OF images: 3\n",
        "# Number  of images: 3\n",
        "# Number of images : 3\n",
        "# Number of image: 3\n",
        "## Number of images: 3\n",
        "# Number of images- 3\n",
        "# Number of images\uff1a 3\n",
    ],
    ids=[
        "fullwidth-digit",
        "lower-case",
        "upper-case",
        "mixed-case",
        "missing-colon",
        "equals-sign",
        "upper-case-of",
        "two-spaces-inside",
        "space-before-colon",
        "singular-image",
        "double-hash",
        "dash-for-colon",
        "fullwidth-colon",
    ],
)
def test_other_count_comments_are_ordinary_comments(tmp_path, line):
    # FULLWIDTH DIGIT THREE is not an ASCII digit, the phrase is matched case-sensitively, and the colon is
    # part of it; J-45f (R222): '=' does not stand for the colon, and the phrase is matched letter for
    # letter - one space between its words, none before the colon, 'images' plural, a single '#'; J-45g
    # (R229): '-' and U+FF1A FULLWIDTH COLON do not stand for the colon either
    text = HEADER + line + "1 1 0 0 0 0 0 0 1 a.jpg\n\n2 1 0 0 0 0 0 0 1 b.jpg\n\n"
    (tmp_path / "images.txt").write_text(text, encoding="utf-8")
    assert [p.name for p in poses.read_colmap_images_txt(tmp_path / "images.txt")] == ["a.jpg", "b.jpg"]


def test_count_comment_in_the_points2d_slot_is_not_a_count(tmp_path):
    # the line right after a header is that image's POINTS2D line whatever it holds
    a, b = "1 1 0 0 0 0 0 0 1 a.jpg\n", "2 1 0 0 0 0 0 0 1 b.jpg\n\n"
    (tmp_path / "images.txt").write_text(HEADER + a + "#Number of images:5\n" + b, encoding="utf-8")
    assert [p.name for p in poses.read_colmap_images_txt(tmp_path / "images.txt")] == ["a.jpg", "b.jpg"]
    (tmp_path / "images.txt").write_text(HEADER + a + COUNT.format(5) + b, encoding="utf-8")
    msg = f"images.txt:6: POINTS2D line has 10 values, not X Y POINT3D_ID triples {PTS_HINT}"
    with pytest.raises(ValueError, match=re.escape(msg) + "$"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


@pytest.mark.usefixtures("default_int_string_limit")
@pytest.mark.parametrize(
    "digits",
    ["9" * 4301, "0" * 4300 + "3", "9" * 4302, "9" * 10000, "9" * 10001],
    ids=["4301-digits", "4301-with-leading-zeros", "4302-digits", "10000-digits", "10001-digits"],
)
def test_count_past_the_int_string_limit_is_refused_with_its_line(tmp_path, digits):
    # J-45g (R229): Python 3.11+ int() refuses more digits than sys.get_int_max_str_digits() (4300 by default,
    # leading zeros included); the count is refused with its file and line instead of int()'s own error.
    # J-45h (R236): the whole path as given, the digit count past 4301, and int()'s error kept as the cause
    path = tmp_path / "images.txt"
    text = HEADER + "1 1 0 0 0 0 0 0 1 a.jpg\n\n" + f"# Number of images: {digits}\n"
    path.write_text(text, encoding="utf-8")
    msg = f"{path}:7: the image count has {len(digits)} digits, more than Python's int string limit of 4300"
    with pytest.raises(ValueError, match="^" + re.escape(msg) + "$") as refused:
        poses.read_colmap_images_txt(path)
    with pytest.raises(ValueError) as by_int:  # J-45i (R246): the cause is int()'s own error, words and all
        int(digits)
    assert type(refused.value.__cause__) is ValueError and str(refused.value.__cause__) == str(by_int.value)


@pytest.mark.usefixtures("default_int_string_limit")
def test_count_past_the_limit_names_a_relative_path_as_given(tmp_path, monkeypatch):
    # J-45i (R246): the path as given is a relative one here (the other cases give tmp_path, which is absolute
    # and resolved already), and the digits are counted alone in an indented line with gaps and COLMAP's tail
    monkeypatch.chdir(tmp_path)
    given = os.path.join("data", "images.txt")
    os.mkdir("data")
    line = "  #  Number of images:   " + "9" * 4301 + ", mean observations per image: 1.5\n"
    Path(given).write_text(HEADER + "1 1 0 0 0 0 0 0 1 a.jpg\n\n" + line, encoding="utf-8")
    msg = f"{given}:7: the image count has 4301 digits, more than Python's int string limit of 4300"
    with pytest.raises(ValueError, match="^" + re.escape(msg) + "$"):
        poses.read_colmap_images_txt(given)


# J-45i (R246): what a child pytest prints depends on these, so a child does not get them from this process -
# PYTEST_ADDOPTS=-v or -qq made the summary check of the J-45h meta-test fail although the file was fine
NOT_FOR_A_CHILD = ("PYTEST_ADDOPTS", "PYTEST_PLUGINS")


def _env_for_a_child(**extra):
    # the child imports golmok_tools from where this process did (an editable install or PYTHONPATH)
    root = str(Path(poses.__file__).resolve().parents[2])
    paths = [root, os.environ.get("PYTHONPATH", "")]
    env = {k: v for k, v in os.environ.items() if k not in NOT_FOR_A_CHILD}
    return {**env, "PYTHONPATH": os.pathsep.join(p for p in paths if p), **extra}


@pytest.mark.parametrize(
    "limit,digits,said",
    [
        ("640", "9" * 641, ":7: the image count has 641 digits, more than Python's int string limit of 640"),
        ("0", "9" * 4301, f": the header says {'9' * 4301} images but 1 were read {COUNT_HINT}"),
    ],
    ids=["limit-640", "limit-off"],
)
def test_count_under_another_int_string_limit(tmp_path, limit, digits, said):
    # J-45h (R236): the refusal follows the limit in force, not a fixed 4300: in a child under
    # -X int_max_str_digits=640 a 641-digit count is refused naming 640, and with the limit off (0) a
    # 4301-digit count is read as a count (a refusal fixed at 4300 digits would refuse it)
    path = tmp_path / "images.txt"
    text = HEADER + "1 1 0 0 0 0 0 0 1 a.jpg\n\n" + f"# Number of images: {digits}\n"
    path.write_text(text, encoding="utf-8")
    code = "import sys\nfrom golmok_tools.align import poses\n"
    code += "try:\n    poses.read_colmap_images_txt(sys.argv[1])\nexcept ValueError as e:\n    print(e)\n"
    args = [sys.executable, "-B", "-X", f"int_max_str_digits={limit}", "-c", code, str(path)]
    r = subprocess.run(args, capture_output=True, text=True, timeout=120, env=_env_for_a_child())
    assert (r.returncode, r.stderr, r.stdout) == (0, "", f"{path}{said}\n")


# J-45i (R246), J-45j (R255): a child pytest of this file that stands for a real child runs with this variable
# set to the path of a file that its parent wrote with CHILD_MARK in it right before starting it (J-45k, R271:
# less than MARK_AGE s before the child imported this file; to prove the guards, some tests below
# start children without the variable or with it set to "1"). With the variable set (to any value) the tests
# below that start child pytests are not defined and _start_a_child refuses to start a child, so no child
# pytest of this file starts another one, whatever the names; test_the_child_marker_comes_from_this_file fails
# when the variable is set to anything else (exported by mistake, it would drop those tests without a word).
# Every child that runs tests also gets one -k (pytest keeps only the last -k) that leaves those tests out by
# the names they have now (STARTERS); the collect-only children get no -k unless the test gives one
A_CHILD = "GOLMOK_TEST_ALIGN_COLMAP_CHILD"
CHILD_MARK = "a child pytest of tools/tests/test_align_colmap.py"
IMPORTED = time.time()  # when this file was imported (in a child: just after its parent wrote the marker)
MARK_AGE = 600  # seconds
REAP_TIMEOUT = 10  # seconds: reading the pipes of a child whose group was killed
STARTERS = []
LIMIT_PROBE = """import os
import sys

import pytest


def _note(*words):
    with open(os.environ["GOLMOK_LIMIT_NOTES"], "a", encoding="utf-8") as f:
        f.write(" ".join(map(str, words)) + "\\n")


def pytest_configure(config):
    marker = "set" if "GOLMOK_TEST_ALIGN_COLMAP_CHILD" in os.environ else "-"
    _note("start", marker, sys.get_int_max_str_digits())


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item):
    _note("before", item.name, sys.get_int_max_str_digits())
    return (yield)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    _note("during", item.name, sys.get_int_max_str_digits())
    return (yield)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item, nextitem):
    try:
        return (yield)
    finally:
        _note("after", item.name, sys.get_int_max_str_digits())
"""
CHILD_PYTEST = ["-B", "-m", "pytest", "-q", "--color=no", "-p", "no:cacheprovider"]
CHILD_CWD = Path(__file__).parents[1]
LIMIT_USERS = (
    test_count_line_forms_and_a_file_without_images,
    test_count_past_the_int_string_limit_is_refused_with_its_line,
    test_count_past_the_limit_names_a_relative_path_as_given,
)


def _a_child_of_this_file():
    # true when the variable names a file that holds CHILD_MARK (its parent wrote it in its tmp_path) and that
    # was written by this run - J-45k (R271): at most MARK_AGE s before this file was imported, not after
    try:
        path = Path(os.environ[A_CHILD])
        age = IMPORTED - path.stat().st_mtime
        return path.read_text(encoding="utf-8") == CHILD_MARK and -1 <= age < MARK_AGE
    except (KeyError, OSError):
        return False


def _start_a_child(cmd, env, timeout):
    # J-45j (R255): every child process of the tests below starts here. With the variable set (in a child of
    # this file) it refuses before starting anything. The child leads a new session, so on a timeout its whole
    # process group is killed, with the grandchildren that stayed in it; where os.killpg is missing (Windows)
    # only the child is killed. J-45k (R271): the same when anything else ends the wait (Ctrl-C's
    # KeyboardInterrupt too - the child, in its own session, does not get the terminal's SIGINT); then the
    # pipes are read for at most REAP_TIMEOUT s (a grandchild that left the group may hold them) and the
    # exception goes on. J-45l (R292): killpg on a group that has ended (macOS: EPERM while its members are
    # not yet waited for) or is gone is no error, so the exception that ended the wait is the one that goes on
    if A_CHILD in os.environ:
        pytest.fail(f"{A_CHILD} is set: a child of this file does not start children")
    pipe = subprocess.PIPE
    p = subprocess.Popen(
        cmd, stdout=pipe, stderr=pipe, text=True, env=env, cwd=CHILD_CWD, start_new_session=True
    )
    try:
        out, err = p.communicate(timeout=timeout)
    except BaseException:
        if hasattr(os, "killpg"):
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(p.pid, signal.SIGKILL)
        else:
            p.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            p.communicate(timeout=REAP_TIMEOUT)
        raise
    return subprocess.CompletedProcess(cmd, p.returncode, out, err)


def _child_env(tmp_path, marker, **extra):
    # marker True: the variable names a marker file written in tmp_path (a real child of this file); a string:
    # the variable has that value; False: the child gets no variable
    env = _env_for_a_child(PYTHONDONTWRITEBYTECODE="1", **extra)
    if marker is True:
        (tmp_path / "child-marker.txt").write_text(CHILD_MARK, encoding="utf-8")
        env[A_CHILD] = str(tmp_path / "child-marker.txt")
    elif marker:
        env[A_CHILD] = marker
    return env


def _run_command(*args, select=None):
    # a child pytest of this file that runs tests: one -k that leaves the starters out and, with select, keeps
    # only the tests that select names
    leave_out = f"not ({' or '.join(STARTERS)})"
    k = leave_out if select is None else f"({select}) and {leave_out}"
    return [sys.executable, *CHILD_PYTEST, "-p", "limit_probe", "-k", k, *args, __file__]


def _run_this_file_in_a_child(tmp_path, limit, *args, select=None, marker=True):
    # a child pytest of this file under PYTHONINTMAXSTRDIGITS=limit with a plugin that notes the limit at its
    # start (with whether the variable is set) and before, during and after each test; returns the run and the
    # notes as [what, test or set/-, limit] rows
    (tmp_path / "limit_probe.py").write_text(LIMIT_PROBE, encoding="utf-8")
    notes = tmp_path / "limit-notes.txt"
    env = _child_env(tmp_path, marker, PYTHONINTMAXSTRDIGITS=limit, GOLMOK_LIMIT_NOTES=str(notes))
    env["PYTHONPATH"] = os.pathsep.join([str(tmp_path), env["PYTHONPATH"]])
    r = _start_a_child(_run_command(*args, select=select), env, 600)
    rows = [x.split(" ") for x in notes.read_text(encoding="utf-8").splitlines()] if notes.exists() else []
    return r, rows


def _collected(tmp_path, *args, marker):
    # the test ids that a collect-only child of this file finds (nothing runs), with the -k in args if any
    env = _child_env(tmp_path, marker)
    r = _start_a_child([sys.executable, *CHILD_PYTEST, "--collect-only", *args, __file__], env, 300)
    assert r.returncode == 0, (r.stdout[-3000:], r.stderr[-3000:])
    return {x.split("::", 1)[1] for x in r.stdout.splitlines() if "::" in x}


def _passed(r):
    # the number in 'N passed' of a child's summary (0 when there is none), wherever the line is
    m = re.search(r"\b(\d+) passed\b", r.stdout)
    return int(m.group(1)) if m else 0


def _starts_children(test):
    STARTERS.append(test.__name__)
    return test


def test_the_child_marker_comes_from_this_file():
    # J-45j (R255): passes without the variable and in a child that this file started; fails when the variable
    # is set to anything else, because then the tests that start children are not defined
    if A_CHILD in os.environ:
        assert _a_child_of_this_file(), f"{A_CHILD}={os.environ[A_CHILD]!r} is not a marker of this file"


@pytest.mark.parametrize("value", ["1", "0", "", "marker"], ids=["1", "0", "empty", "marker"])
def test_start_a_child_refuses_when_the_variable_is_set(tmp_path, monkeypatch, value):
    # J-45j (R255): with the variable set _start_a_child fails the test and starts nothing. J-45k (R271): to
    # any value, a real child's marker path too; the program does not exist, so a Popen before the refusal
    # would raise FileNotFoundError; the failure is exactly pytest's Failed (not a skip), with the whole text
    if value == "marker":
        value = _child_env(tmp_path, True)[A_CHILD]
    monkeypatch.setenv(A_CHILD, value)
    try:
        _start_a_child([str(tmp_path / "no-such-program")], dict(os.environ), 60)
    except BaseException as e:
        caught = e
    else:
        caught = None
    assert type(caught) is pytest.fail.Exception, repr(caught)
    assert str(caught) == f"{A_CHILD} is set: a child of this file does not start children"


@pytest.mark.parametrize(
    ("offset", "want"),
    [(-599, True), (-0.5, True), (0.5, True), (-601, False), (1.5, False)],
    ids=["599-s-old", "half-s-old", "half-s-ahead", "601-s-old", "1.5-s-ahead"],
)
def test_the_marker_window_is_from_the_import_time(tmp_path, monkeypatch, offset, want):
    # J-45l (R292): a marker counts when it was written at most MARK_AGE s before this file was imported
    # and at most 1 s after (file times and the clock may differ that much); IMPORTED is moved an hour back,
    # so the window is measured from the import time, not from now
    monkeypatch.setattr(sys.modules[__name__], "IMPORTED", time.time() - 3600)
    path = tmp_path / "child-marker.txt"
    path.write_text(CHILD_MARK, encoding="utf-8")
    os.utime(path, (IMPORTED + offset, IMPORTED + offset))
    monkeypatch.setenv(A_CHILD, str(path))
    assert _a_child_of_this_file() is want


@pytest.mark.parametrize(
    ("offset", "want"),
    [(-600, False), (-599.999, True), (1, True), (1.001, False)],
    ids=["600-s-old", "599.999-s-old", "1-s-ahead", "1.001-s-ahead"],
)
def test_the_marker_window_edges_are_exact(tmp_path, monkeypatch, offset, want):
    # J-45m (R302): the window is from MARK_AGE s before the import time (that edge left out) to 1 s after
    # it (that edge kept), to the nanosecond: IMPORTED is a whole second and the file time is set in
    # nanoseconds, so neither the clock nor the file system rounds the two edges
    whole = float(int(time.time()) - 3600)
    monkeypatch.setattr(sys.modules[__name__], "IMPORTED", whole)
    path = tmp_path / "child-marker.txt"
    path.write_text(CHILD_MARK, encoding="utf-8")
    ns = int(whole) * 1_000_000_000 + round(offset * 1_000_000_000)
    os.utime(path, ns=(ns, ns))
    monkeypatch.setenv(A_CHILD, str(path))
    assert _a_child_of_this_file() is want


def _gone(*pids):
    # True when every pid has gone within 10 s (those still there are killed, then False)
    for _ in range(200):
        left = []
        for pid in pids:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                continue
            left.append(pid)
        if not left:
            return True
        time.sleep(0.05)
    for pid in left:
        os.kill(pid, signal.SIGKILL)
    return False


if A_CHILD not in os.environ:

    @_starts_children
    @pytest.mark.parametrize("limit", ["0", "640", "4301", "10000"])
    def test_this_file_under_other_int_string_limits(tmp_path, limit):
        # J-45h (R236): with PYTHONINTMAXSTRDIGITS from 640 to 4299 this file used to fail to collect (an int
        # of 4300 digits in a parametrize list) and with 0 or more than 4300 the 4301-digit tests failed; now
        # it collects and every test passes under each limit. J-45i (R246): the child's limit is the one set,
        # and the summary is found wherever it is, with the child's stderr in the message
        r, rows = _run_this_file_in_a_child(tmp_path, limit)
        said = (r.returncode, r.stdout[-3000:], r.stderr[-3000:])
        assert r.returncode == 0 and _passed(r) > 0, said
        assert rows[:1] == [["start", "set", limit]], said

    @_starts_children
    @pytest.mark.parametrize("before", ["0", "640"])
    def test_the_limit_fixture_puts_the_limit_back(tmp_path, before):
        # J-45i (R246): in a child whose limit is 0 or 640 (this process's limit is not touched) every test
        # that uses default_int_string_limit runs under 4300 and finds the child's own limit again after it
        users = {f.__name__ for f in LIMIT_USERS}
        r, rows = _run_this_file_in_a_child(tmp_path, before, select=" or ".join(sorted(users)))
        said = (r.returncode, r.stdout[-3000:], r.stderr[-3000:], rows[:6])
        tests = [x[1] for x in rows if x[0] == "during"]
        assert r.returncode == 0 and _passed(r) == len(tests) == 22, said
        assert all(t.split("[")[0] in users for t in tests), said
        steps = (("before", before), ("during", "4300"), ("after", before))
        want = [[w, t, lim] for t in tests for w, lim in steps]
        assert rows == [["start", "set", before], *want], said

    @_starts_children
    def test_a_child_has_none_of_the_tests_that_start_children(tmp_path):
        # J-45i (R246): proves the variable alone (no -k) without running anything (collection only): with it
        # the child collects none of the tests that start children, without it it collects them, and nothing
        # else differs
        everything, in_a_child = _collected(tmp_path, marker=False), _collected(tmp_path, marker=True)
        starters = set(STARTERS)
        gone = sorted(everything - in_a_child)
        assert in_a_child < everything and {t.split("[")[0] for t in gone} == starters, gone
        assert not {t.split("[")[0] for t in in_a_child} & starters
        assert len(starters) == 12 and len(gone) == 4 + 2 + 1 + 1 + 1 + 3 + 1 + 1 + 2 + 1 + 3 + 1, gone

    @_starts_children
    def test_the_k_of_a_child_alone_leaves_the_starters_out(tmp_path):
        # J-45j (R255): a child that runs tests gets one -k, and that -k alone (in a child without the
        # variable, where the starters are defined) collects what the variable alone collects; with the names
        # of the three tests that use default_int_string_limit it collects their 22 cases only
        in_a_child = _collected(tmp_path, marker=True)
        users = {f.__name__ for f in LIMIT_USERS}
        for select, want in ((None, in_a_child), (" or ".join(sorted(users)), None)):
            cmd = _run_command(select=select)
            assert cmd.count("-k") == 1, cmd
            got = _collected(tmp_path, "-k", cmd[cmd.index("-k") + 1], marker=False)
            if want is None:
                want = {t for t in in_a_child if t.split("[")[0] in users}
                assert len(want) == 22, want
            assert got == want, sorted(got ^ want)

    @_starts_children
    def test_a_child_does_not_take_this_process_pytest_settings(tmp_path, monkeypatch):
        # J-45j (R255): PYTEST_ADDOPTS and PYTEST_PLUGINS of this process would break the child (an option and
        # a plugin that do not exist), and PY_COLORS=1 would colour its output without --color=no
        monkeypatch.setenv("PYTEST_ADDOPTS", "--golmok-no-such-option")
        monkeypatch.setenv("PYTEST_PLUGINS", "golmok_no_such_plugin")
        monkeypatch.setenv("PY_COLORS", "1")
        r, _ = _run_this_file_in_a_child(
            tmp_path, "0", select="test_quaternion_order_and_hamilton_convention"
        )
        said = (r.returncode, r.stdout[-3000:], r.stderr[-3000:])
        assert r.returncode == 0 and _passed(r) == 1 and "\x1b[" not in r.stdout + r.stderr, said

    @_starts_children
    @pytest.mark.parametrize("kind", ["1", "other-text", "old-marker"])
    def test_a_variable_exported_by_mistake_fails_the_marker_test(tmp_path, kind):
        # J-45j (R255): in a child whose variable is "1" (not a marker file) the marker test fails, naming it.
        # J-45k (R271): also a file of that name with other text, and a marker file written an hour ago (by an
        # earlier run), so the marker comes from this run of this file
        value = kind
        if kind != "1":
            path = tmp_path / "old" / "child-marker.txt"
            path.parent.mkdir()
            path.write_text(CHILD_MARK if kind == "old-marker" else "a child pytest", encoding="utf-8")
            hour_ago = time.time() - 3600
            if kind == "old-marker":
                os.utime(path, (hour_ago, hour_ago))
            value = str(path)
        r, _ = _run_this_file_in_a_child(
            tmp_path, "0", select="test_the_child_marker_comes_from_this_file", marker=value
        )
        said = (r.returncode, r.stdout[-3000:], r.stderr[-3000:])
        assert r.returncode == 1 and re.search(r"\b1 failed\b", r.stdout), said
        assert f"{A_CHILD}={value!r} is not a marker of this file" in r.stdout, said

    @_starts_children
    @pytest.mark.skipif(
        not hasattr(os, "killpg"), reason="no os.killpg (Windows): a timed-out child is killed alone"
    )
    def test_a_child_that_times_out_is_killed_with_its_process_group(tmp_path):
        # J-45j (R255): the child starts a sleeper (a grandchild) and sleeps; at the timeout _start_a_child
        # kills the child's process group, so the sleeper is gone as well (it is killed here if it is not)
        pid_file = tmp_path / "sleeper.pid"
        code = "import subprocess, sys, time\n"
        code += "quiet = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}\n"
        code += "s = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], **quiet)\n"
        code += f"with open({str(pid_file)!r}, 'w') as f:\n    f.write(str(s.pid))\ntime.sleep(60)\n"
        with pytest.raises(subprocess.TimeoutExpired):
            _start_a_child([sys.executable, "-c", code], _env_for_a_child(), 2)
        pid = int(pid_file.read_text())
        for _ in range(200):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(pid, signal.SIGKILL)
            pytest.fail(f"the sleeper {pid} outlived the timeout")

    @_starts_children
    @pytest.mark.skipif(
        not hasattr(os, "killpg"), reason="no os.killpg (Windows): an interrupted wait kills the child alone"
    )
    def test_an_interrupted_wait_kills_the_process_group(tmp_path, monkeypatch):
        # J-45k (R271): Ctrl-C in this process (here the first wait raises KeyboardInterrupt once the child
        # has started its sleeper) kills the child's whole group before the KeyboardInterrupt goes on
        pid_file = tmp_path / "pids.txt"
        code = "import os, subprocess, sys, time\n"
        code += "quiet = {'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}\n"
        code += "s = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], **quiet)\n"
        code += f"with open({str(pid_file)!r} + '.tmp', 'w') as f:\n"
        code += "    f.write(f'{os.getpid()} {s.pid}')\n"
        code += f"os.replace({str(pid_file)!r} + '.tmp', {str(pid_file)!r})\ntime.sleep(60)\n"
        wait = subprocess.Popen.communicate

        def interrupted(self, *args, **kwargs):
            monkeypatch.setattr(subprocess.Popen, "communicate", wait)
            for _ in range(200):
                if pid_file.exists():
                    break
                time.sleep(0.05)
            raise KeyboardInterrupt

        monkeypatch.setattr(subprocess.Popen, "communicate", interrupted)
        with pytest.raises(KeyboardInterrupt):
            _start_a_child([sys.executable, "-c", code], _env_for_a_child(), 60)
        child, sleeper = map(int, pid_file.read_text().split())
        assert _gone(child, sleeper), "the child or its sleeper outlived the interrupted wait"

    @_starts_children
    @pytest.mark.skipif(not hasattr(os, "killpg"), reason="no os.killpg (Windows): a child is killed alone")
    @pytest.mark.parametrize("state", ["ended", "reaped"])
    def test_an_interrupt_after_the_child_ended_is_still_the_interrupt(tmp_path, monkeypatch, state):
        # J-45l (R292): Ctrl-C after the child has ended - its group is then ended members not yet waited for
        # (os.killpg: PermissionError on macOS) or gone (ProcessLookupError) - is still the
        # KeyboardInterrupt, and the child is reaped
        done = tmp_path / "done.txt"
        wait = subprocess.Popen.communicate
        seen = []

        def interrupted(self, *args, **kwargs):
            monkeypatch.setattr(subprocess.Popen, "communicate", wait)
            seen.append(self)
            for _ in range(200):
                if done.exists():
                    break
                time.sleep(0.05)
            time.sleep(1)  # the child ends right after writing the file
            if state == "reaped":
                self.wait()
            raise KeyboardInterrupt

        monkeypatch.setattr(subprocess.Popen, "communicate", interrupted)
        code = f"open({str(done)!r}, 'w').close()\n"
        with pytest.raises(KeyboardInterrupt):
            _start_a_child([sys.executable, "-c", code], _env_for_a_child(), 60)
        assert [p.returncode for p in seen] == [0]

    @_starts_children
    @pytest.mark.skipif(not hasattr(os, "killpg"), reason="no os.killpg (Windows): a child is killed alone")
    def test_a_timeout_after_the_child_ended_is_the_timeout(tmp_path):
        # J-45m (R302): the child ends at once, but a grandchild in its own session keeps the pipes open for
        # 3 s, so the wait (1 s) times out after the child has ended - its group then holds only the child not
        # yet waited for (os.killpg: PermissionError on macOS). No monkeypatch: the wait's TimeoutExpired
        # comes out after the reap has read the pipes to their end, and the child is reaped (its pid is gone)
        pid_file = tmp_path / "child.pid"
        code = "import os, subprocess, sys\n"
        code += "holder = [sys.executable, '-c', 'import time; time.sleep(3)']\n"
        code += "subprocess.Popen(holder, start_new_session=True)\n"
        code += f"with open({str(pid_file)!r}, 'w') as f:\n    f.write(str(os.getpid()))\n"
        start = time.monotonic()
        with pytest.raises(subprocess.TimeoutExpired) as caught:
            _start_a_child([sys.executable, "-c", code], _env_for_a_child(), 1)
        took = time.monotonic() - start
        assert caught.value.timeout == 1, caught.value
        with pytest.raises(ProcessLookupError):  # reaped: no zombie is left behind
            os.kill(int(pid_file.read_text()), 0)
        assert 2 < took < 10, took

    @_starts_children
    @pytest.mark.skipif(not hasattr(os, "killpg"), reason="no os.killpg (Windows): a child is killed alone")
    @pytest.mark.parametrize(
        "error",
        [OSError(22, "Invalid argument"), RuntimeError("another"), subprocess.TimeoutExpired("killpg", 5)],
        ids=["EINVAL", "another-exception", "a-timeout"],
    )
    def test_another_killpg_error_comes_out(tmp_path, monkeypatch, error):
        # J-45m (R302): only an ended group (PermissionError) or a gone one (ProcessLookupError) is no error;
        # any other error of os.killpg comes out in place of the wait's TimeoutExpired (the child is killed
        # here)
        pid_file = tmp_path / "child.pid"
        code = f"import os, time\nwith open({str(pid_file)!r}, 'w') as f:\n    f.write(str(os.getpid()))\n"
        code += "time.sleep(3)\n"
        calls = []

        def killpg(pid, sig):
            calls.append(sig)
            raise error

        monkeypatch.setattr(os, "killpg", killpg)
        try:
            with pytest.raises(type(error)) as caught:
                _start_a_child([sys.executable, "-c", code], _env_for_a_child(), 0.5)
        finally:
            monkeypatch.undo()
            with contextlib.suppress(OSError, ValueError):
                os.kill(int(pid_file.read_text()), signal.SIGKILL)
        assert caught.value is error and calls == [signal.SIGKILL], (caught.value, calls)

    @_starts_children
    @pytest.mark.skipif(not hasattr(os, "killpg"), reason="no os.killpg (Windows): no process group to leave")
    def test_the_reap_after_a_timeout_has_its_own_limit(tmp_path, monkeypatch):
        # J-45k (R271): a grandchild that leaves the group (its own session) keeps the stdout pipe open for
        # 15 s; the reap gives up after REAP_TIMEOUT (3 s here) instead of waiting for it. J-45l (R292): the
        # wait (1 s) and the reap (3 s) have different limits, so the TimeoutExpired that comes out is the
        # wait's. J-45m (R302): the whole takes the wait and the reap (4 s) - not two waits (2 s)
        monkeypatch.setattr(sys.modules[__name__], "REAP_TIMEOUT", 3)
        pid_file = tmp_path / "holder.pid"
        code = "import subprocess, sys, time\n"
        code += "holder = [sys.executable, '-c', 'import time; time.sleep(15)']\n"
        code += "s = subprocess.Popen(holder, start_new_session=True)\n"
        code += f"with open({str(pid_file)!r}, 'w') as f:\n    f.write(str(s.pid))\ntime.sleep(60)\n"
        start = time.monotonic()
        with pytest.raises(subprocess.TimeoutExpired) as caught:
            _start_a_child([sys.executable, "-c", code], _env_for_a_child(), 1)
        took = time.monotonic() - start
        assert caught.value.timeout == 1, caught.value
        with contextlib.suppress(ProcessLookupError):
            os.kill(int(pid_file.read_text()), signal.SIGKILL)
        assert 3.8 < took < 10, took


def test_non_ascii_image_name_is_read_as_written(tmp_path):
    # the ASCII check is for IMAGE_ID and CAMERA_ID only; NAME is any text
    centres, rots = sim3_scene(n=1, seed=17)
    text = HEADER + image_line(1, centres[0], rots[0], "골목_001.jpg") + "\n\n"
    (tmp_path / "images.txt").write_text(text, encoding="utf-8")
    (got,) = poses.read_colmap_images_txt(tmp_path / "images.txt")
    assert got.name == "골목_001.jpg"
    assert np.allclose(got.position, centres[0], atol=1e-9)


def test_id_check_comes_before_the_finite_centre_check(tmp_path):
    # IMAGE_ID is not an integer and TX is inf: the ID message, not "camera centre is not finite"
    (tmp_path / "images.txt").write_text(HEADER + "x 1 0 0 0 inf 2 3 1 a.jpg\n\n", encoding="utf-8")
    msg = f"images.txt:5: IMAGE_ID and CAMERA_ID must be unsigned ASCII integers, got 'x' and '1' {ID_HINT}"
    with pytest.raises(ValueError, match=re.escape(msg) + "$"):
        poses.read_colmap_images_txt(tmp_path / "images.txt")


@pytest.mark.parametrize("head", [HEADER + COUNT.format(2), ""], ids=["comments", "no-comments"])
def test_utf8_byte_order_mark_is_dropped(tmp_path, head):
    text = head + "1 1 0 0 0 0 0 0 1 a.jpg\n\n2 1 0 0 0 0 0 0 1 b.jpg\n\n"
    (tmp_path / "images.txt").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    assert [p.name for p in poses.read_colmap_images_txt(tmp_path / "images.txt")] == ["a.jpg", "b.jpg"]


def test_poses_format_default_is_realityscan():
    a = build_parser().parse_args(["run", "--zone", "z", "--basemap", "b"])
    assert a.poses_format == "realityscan"
    b = build_parser().parse_args(["run", "--zone", "z", "--basemap", "b", "--poses-format", "colmap"])
    assert b.poses_format == "colmap"


# -- end to end on the test_align synthetic zone (same scene as test_align.test_gps_prior_path) ---------


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    pytest.importorskip("trimesh")
    pytest.importorskip("scipy")
    ta = pytest.importorskip("test_align")
    from argparse import Namespace

    from golmok_tools.basemap.build import build
    from golmok_tools.zone import transform as zt

    d = tmp_path_factory.mktemp("bm")
    ta.tb.write_shp(d / "bld.shp")
    ta.tb.write_dem(d / "dem.tif")
    bm = build(
        Namespace(
            buildings=d / "bld.shp",
            dem=[str(d / "dem.tif")],
            ortho=[],
            center=f"{ta.LAT},{ta.LON}",
            radius=400.0,
            out=d / "out",
            height_field="A16",
            floors_field="FLOORS",
            usage_field="A9",
            id_field="A1",
            src_crs=None,
            encoding="cp949",
            tile_size=200.0,
            terrain_spacing=10.0,
            texture_size=512,
            geoid_offset=0.0,
            exclude=None,
            no_terrain=False,
        )
    )
    basemap = (d / "out", bm)
    origin = (ta.LAT, ta.LON, bm["origin"]["height_ellipsoidal"])
    rng = np.random.default_rng(3)
    truth = rng.uniform(-12, 12, (12, 3))
    truth[:, 2] = 1.6
    local = truth - np.array([30.0, -20.0, 0.0])  # camera centres in zone-local
    lon, lat, h = zt.enu_to_lonlat(truth + rng.normal(0, 1.0, truth.shape), origin)
    g = tmp_path_factory.mktemp("in")
    (g / "gps.csv").write_text(
        "name,lat,lon,alt\n"
        + "\n".join(
            f"IMG_{i:04d}.tif,{la},{lo},{hh}" for i, (la, lo, hh) in enumerate(zip(lat, lon, h, strict=True))
        ),
        encoding="utf-8",
    )
    csv_lines = ["#name,x,y,alt,yaw,pitch,roll,f,px,py,k1,k2,k3,k4,t1,t2"]
    csv_lines += [
        f"IMG_{i:04d}.DNG,{p[0]},{p[1]},{p[2]},0,0,0,30,0,0,0,0,0,0,0,0" for i, p in enumerate(local)
    ]
    (g / "cams.csv").write_text("\n".join(csv_lines), encoding="utf-8")
    model = g / "aligned_txt"
    model.mkdir()
    rots = [random_rotation(rng) for _ in range(len(local))]
    body = []
    for i, (c, r) in enumerate(zip(local, rots, strict=True)):
        body.append(image_line(i + 1, c, r, f"IMG_{i:04d}.JPG", sign=-1.0 if i % 2 else 1.0))
        body.append("" if i % 2 else "1.0 2.0 -1")
    (model / "images.txt").write_text(HEADER + "\n".join(body) + "\n", encoding="utf-8")
    return ta, basemap, g


COMMON = ["--ground", "--already-georeferenced", "--max-points", "20000", "--max-corr-m", "3.0"]
COMMON += ["--max-shift-m", "50", "--max-yaw-deg", "10"]


def _cli(ta, basemap, g, tmp_path, capsys, extra):
    zone = ta.make_perturbed_zone(tmp_path, basemap, yaw_deg=0.0, shift=(30.0, -20.0))
    argv = ["run", "--zone", str(zone), "--basemap", str(basemap[0]), "--gps", str(g / "gps.csv")]
    capsys.readouterr()
    rc = main(argv + extra + COMMON)
    return rc, json.loads(capsys.readouterr().out)


def test_colmap_prior_matches_realityscan_csv_run(scene, tmp_path, capsys):
    ta, basemap, g = scene
    (tmp_path / "csv").mkdir()
    (tmp_path / "colmap").mkdir()
    rc_csv, csv_rep = _cli(ta, basemap, g, tmp_path / "csv", capsys, ["--poses", str(g / "cams.csv")])
    rc_col, col_rep = _cli(
        ta,
        basemap,
        g,
        tmp_path / "colmap",
        capsys,
        ["--poses", str(g / "aligned_txt"), "--poses-format", "colmap"],
    )
    assert rc_csv == 0 and rc_col == 0
    a, b = csv_rep["gps_prior"], col_rep["gps_prior"]
    assert a["pairs"] == b["pairs"] == 12
    assert a["inliers"] == b["inliers"]
    assert b["rmse_m"] == pytest.approx(a["rmse_m"], abs=1e-6)
    assert np.allclose(b["shift_m"], a["shift_m"], atol=1e-6)
    assert np.allclose(col_rep["correction_area_enu"]["shift_m"][:2], [30.0, -20.0], atol=0.5)


def test_colmap_binary_only_folder_stops_with_converter_hint(scene, tmp_path, capsys):
    ta, basemap, g = scene
    binonly = tmp_path / "aligned"
    binonly.mkdir()
    (binonly / "images.bin").write_bytes(b"\0")
    with pytest.raises(
        SystemExit, match=r"--poses-format colmap: .*images\.bin but no images\.txt.*model_converter"
    ):
        _cli(ta, basemap, g, tmp_path, capsys, ["--poses", str(binonly), "--poses-format", "colmap"])


def test_gps_without_poses_is_still_refused(scene, tmp_path, capsys):
    # the form of docs/runbooks/mac-recon.md M3 before J-38 (--gps, no --poses)
    ta, basemap, g = scene
    with pytest.raises(SystemExit, match="--poses와 --gps는 함께 줘야 한다"):
        _cli(ta, basemap, g, tmp_path, capsys, [])
