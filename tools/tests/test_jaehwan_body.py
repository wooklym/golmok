"""J-37: golmok_tools.jaehwan_body builds the mechanical PR-body parts from a synthetic evidence folder."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from golmok_tools import jaehwan_body as jb

# Built line by line: a task-doc fence must not hold a line that starts like a heading or a criteria head.
TASK = "\n".join(
    [
        "J-99 시험 과제",
        "- **할 일**:",
        '  1. `/usr/bin/timeout 120 git -C "$W" fetch origin > "$E/fetch.log" 2>&1; '
        'echo "exit=$?" >> "$E/fetch.log"`',
        '  2. `cd "$W" && gh pr edit "$(cat "$E/pr-number.log")" --body-file "$E/pr-body-final.md"`',
        "- **완료 기준**:",
        "  - (a) 준비: `fetch.log` 끝 줄 `exit=0`, `sha-same.log` `1`.",
        "  - (b) CI: `checks-count.log` 첫 줄 `0`.",
        "  - (c) PR 본문: 공통 완료 기준 (P).",
        "- **병합 시 반영(영록)**: 없음.",
        "(공통 소절 견본)",
        "",
    ]
)
SPEC = """task = "J-99"
e_def = '$TMPDIR/jaehwan/J-99'
size_list = ["fetch.log"]
[[result]]
file = "sha-same.log"
[[criterion]]
id = "a"
checks = [{f = "fetch.log", last = "exit=0"}, {f = "sha-same.log", eq = "1"}]
[[criterion]]
id = "b"
checks = [{f = ["checks-count-2.log", "checks-count.log"], line = 1, eq = "0"}]
[[criterion]]
id = "c"
p = true
checks = [{f = "home-path.log", eq = "0"}]
"""
RULES = "".join(f"{n}. **규칙 {n}** 설명\n" for n in range(1, 13))
NOTES = (
    "@요약\n시험 과제의 요약 한 줄.\n@미확인\n- 없음(시험).\n@병합\n없음\n@점검표\n"
    + "".join(f"규칙 {n}: 규칙 {n} 일을 했다 — fetch.log\n" for n in (1, 2, 3, 4, 6, 7, 8, 9, 10, 11))
    + "@일탈\nnowrap:3: 과제에 없는 gh 명령을 시간 한도 없이 돌렸다 — fetch.log\n"
    + "nowrap:push-cmd.sh:3: 견본 push를 시간 한도 없이 돌렸다 — fetch.log\n"
)
TOOL_LINE = 'cd "$W/tools" && .venv/bin/python -m golmok_tools.jaehwan_body "$E" > "$E/body-build.log" 2>&1'


def put(p: Path, text: str) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")
    return p


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture
def ev(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    e = tmp_path / "jaehwan" / "J-99"
    put(e / "task.txt", TASK)
    put(e / "body-spec.toml", SPEC)
    put(e / "body-notes.txt", NOTES)
    put(e / "rules.md", RULES)
    put(e / "fetch.log", "exit=0\n")
    put(e / "sha-same.log", "1\n")
    put(e / "checks-count.log", "0\n16\n")
    put(e / "branch-files.log", "docs/runbooks/x.md\n")
    put(
        e / "checks.log",
        "python (ubuntu-latest, 3.12)\tpass\t1m\thttps://x\t\nrepo-check\tpass\t9s\thttps://y\t\n",
    )
    s = put(e / "push-cmd.sh", '# J-99 push\nW="$HOME/projects/golmok-jaehwan"; E="$TMPDIR/jaehwan/J-99"\n'
            'git -C "$W" push > "$E/push.log" 2>&1\n')  # fmt: skip
    cmds = [
        '/usr/bin/timeout 120 git -C "$W" fetch origin > "$E/fetch.log" 2>&1; '
        'echo "exit=$?" >> "$E/fetch.log"',
        'printf x > "$E/sha-same.log"',
        'cd "$W" && gh pr list > "$E/overlap.log"',
        'sh "$E/push-cmd.sh"',
        f"{sha(s)}  push-cmd.sh",
        TOOL_LINE,
    ]
    put(e / "commands.txt", "\n".join(cmds) + "\n")
    return e


def run(e: Path, *extra: str) -> int:
    return jb.main([str(e), "--rules", str(e / "rules.md"), *extra])


def body(e: Path) -> str:
    return (e / "pr-body.md").read_text(encoding="utf-8")


def add_cmd(e: Path, *lines: str) -> None:
    with (e / "commands.txt").open("a", encoding="utf-8", newline="\n") as f:
        f.write("".join(ln + "\n" for ln in lines))


def test_segments_drop_literal_strings_and_keep_sh_c():
    assert not any(jb.NET.search(s) for _, s in jb.segments('pgrep -fl "gh pr checks" > "$E/p.log"'))
    assert not any(jb.NET.search(s) for _, s in jb.segments("grep -n -E 'git push|gh ' \"$E/c.txt\""))
    segs = jb.segments(
        "/usr/bin/timeout 600 sh -c 'until [ \"$(gh run list)\" -ge 2 ]; do sleep 30; done' sh x"
    )
    assert len(segs) == 1 and jb.NET.search(segs[0][1]).group(1) == "until"
    assert [r for r, _ in jb.segments('a "x;y" && b || c | d; e 2>&1 & f')] == [
        'a "x;y"',
        "b",
        "c",
        "d",
        "e 2>&1",
        "f",
    ]


def test_rule5_audit_counts_segments_and_git_dash_c(ev):
    add_cmd(
        ev, '/usr/bin/timeout 60 gh pr checks 1 > "$E/a.log"; gh pr checks 1 > "$E/b.log"', "# 정정: 2 — 견본"
    )
    a = jb.audit(jb.Evidence(ev, {}, TASK))
    got = {(loc, n, label, sec) for loc, n, label, sec in a.wrapped}
    assert got == {("commands.txt", 1, "git fetch", "120"), ("commands.txt", 7, "gh pr checks", "60")}
    assert [(loc, n, label, v) for loc, n, label, v in a.unwrapped] == [
        ("commands.txt", 3, "gh pr list", False),
        ("push-cmd.sh", 3, "git push", False),
        ("commands.txt", 7, "gh pr checks", False),
    ]
    line = jb.rule5_line(a)
    assert "감싼 명령 2곳(60초 1곳·120초 1곳)" in line and "감싸지 않은 명령 3곳" in line
    assert "push-cmd.sh 3번 줄 git push" in line


def test_ledger_kinds(ev):
    put(ev / "lost-cmd.sh", "# J-99 never run\necho hi\n")
    put(ev / "nohead-cmd.sh", "echo x\n")
    add_cmd(
        ev,
        'eval "$(cat "$E/x-cmd.txt")"',
        'rm -rf "$TMPDIR/jaehwan/J-98"; echo $? > "$E/rm.rc"',
        'E="$TMPDIR/jaehwan/J-98"; ls "$E" > /dev/null',
        'ls ~/.claude/projects/other/memory > "$E/ls.log"',
        'printf y > "$E/sha-same.log"',
        'sh "$E/push-cmd.sh"',
        "shasum -a 256 push-cmd.sh",
        'sh "$E/gone-cmd.sh"',
        'sh "$E/nohead-cmd.sh"',
        sha(ev / "nohead-cmd.sh"),
        "# 정정: 8 — 견본 정정",
        "# 정정 — 번호 없음",
        'cd "$W" && gh pr edit "$(cat "$E/pr-number.log")" --body-file "$E/pr-body-final.md"',
    )
    a = jb.audit(jb.Evidence(ev, {}, TASK))
    need = {en.key for en in a.entries if en.needs_note}
    free = {en.key for en in a.entries if not en.needs_note}
    assert {"eval:7", "rm:8", "out:8", "out:9", "out:10", "dup:sha-same.log", "rerun:push-cmd.sh"} <= need
    assert {"nohash:12", "nofile:14", "norec:lost-cmd.sh", "head:nohead-cmd.sh", "fix:18", "nowrap:3"} <= need
    assert {"hashfmt:16", "fix:17"} <= free
    assert not any(k.startswith("nowrap:19") for k in need | free)  # the task text gives this command
    fix = next(en for en in a.entries if en.key == "fix:17")
    assert fix.text[1].startswith("  대상 8: rm -rf")
    assert a.errors == []


def test_hash_mismatch_is_refused(ev):
    put(ev / "push-cmd.sh", "# J-99 push\necho changed after the run\n")
    assert run(ev) == 2
    assert not (ev / "pr-body.md").exists()
    assert "해시가 지금 파일과 다르다" in (ev / "body-audit.log").read_text(encoding="utf-8")


def test_build_two_phases(ev):
    assert run(ev) == 0
    text = body(ev)
    heads = [ln for ln in text.splitlines() if ln.startswith("## ")]
    assert heads == [
        "## 요약", "## 바뀐 파일", "## 결과", "## 완료 기준 대조", "## 실행한 명령", "## CI",
        "## 남은 [미확인]", "## 병합 시 반영", "## 제출 전 점검표",
    ]  # fmt: skip
    assert "- (a) 충족 — fetch.log 끝 줄 exit=0, sha-same.log 1" in text
    assert "- (b) 충족 — checks-count.log 1번째 줄 0" in text
    assert jb.P_TODO.format(c="c") in text and jb.R12_TODO in text
    assert "- nowrap:3: 과제에 없는 gh 명령을 시간 한도 없이 돌렸다 — fetch.log" in text
    assert "checks.log 표 2행, 둘째 칸 pass 2행." in text and "- fetch.log: 1줄" in text
    checklist = text.split("## 제출 전 점검표\n", 1)[1]
    assert len([ln for ln in checklist.splitlines() if ln.startswith("- 규칙 ")]) == 12
    put(ev / "checklist.diff", "exit=0\n")
    put(ev / "ph-unfilled.log", "0\n")
    put(ev / "home-path.log", "0\n")
    add_cmd(ev, "awk -f ph.awk", TOOL_LINE)
    assert run(ev) == 0
    assert jb.P_DONE.format(c="c") in body(ev) and jb.R12_DONE in body(ev)
    assert (
        f"commands.txt {len((ev / 'commands.txt').read_text(encoding='utf-8').splitlines())}줄 전체"
        in body(ev)
    )


def test_unmet_and_rerun_file(ev):
    put(ev / "checks-count-2.log", "1\n16\n")
    assert run(ev) == 3
    assert "- (b) **미충족** — 기대와 다른 것: checks-count-2.log 1번째 줄 1" in body(ev)


def test_override_line(ev):
    put(ev / "checks-count.log", "1\n16\n")
    with (ev / "body-spec.toml").open("a", encoding="utf-8") as f:
        f.write('[[override]]\nid = "b"\nverdict = "충족"\nruling = "pending 한 행은 run API success"\n')
    assert run(ev) == 0
    assert (
        "- (b) 충족(영록 판정) — pending 한 행은 run API success — 검사: checks-count.log 1번째 줄 1"
        in body(ev)
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda e: (e / "sha-same.log").unlink(), "근거 파일 없음: sha-same.log"),
        (lambda e: add_cmd(e, "ls"), "마지막 기록이 이 도구"),
        (lambda e: put(e / "body-spec.toml", SPEC.replace('id = "c"', 'id = "d"')), "spec criterion id"),
        (lambda e: put(e / "body-spec.toml", "target_logs = []\n" + SPEC), "모르는 키"),
        (lambda e: put(e / "body-spec.toml", SPEC + "pp = true\n"), "criterion 표에 모르는 키"),
        (lambda e: put(e / "body-notes.txt", NOTES.replace("요약 한 줄", "요약 <n> 한 줄")), "자리표시 글자"),
        (lambda e: put(e / "body-notes.txt", NOTES.replace("규칙 11: ", "규칙 13: ")), "규칙 11 줄이 없다"),
        (
            lambda e: put(e / "body-notes.txt", NOTES.replace("@일탈", "규칙 5: 직접 쓴 줄\n@일탈")),
            "도구가 쓰는 줄",
        ),
        (
            lambda e: put(e / "body-notes.txt", NOTES.replace("nowrap:3: ", "nowrap:4: ")),
            "설명 없음: nowrap:3",
        ),
    ],
)
def test_refusals(ev, change, message):
    change(ev)
    assert run(ev) == 2
    assert not (ev / "pr-body.md").exists()
    assert message in (ev / "body-audit.log").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("규칙 1: 규칙 1 일을 했다 — extract-total.log", "근거 파일 없음 extract-total.log"),
        ("규칙 1: 값은 완료 보고로 보낸다 — fetch.log", "과거형이 아닌 말"),
        ("규칙 1: 모든 명령을 감쌌다 — fetch.log", "'모든'에 'N개 중 N개'"),
        ("규칙 1: 일곱 줄 7개 중 7개, 모든 명령을 감쌌다 — fetch.log", None),
        ("규칙 1: eval로 돌린 명령은 없다 — fetch.log", "부정문이 과정 기록 ['eval:7']"),
    ],
)
def test_notes_lint(ev, line, message):
    add_cmd(ev, 'eval "$(cat "$E/x-cmd.txt")"', TOOL_LINE)
    put(
        ev / "body-notes.txt",
        NOTES.replace("규칙 1: 규칙 1 일을 했다 — fetch.log", line) + "eval:7: 견본 eval\n",
    )
    code = run(ev)
    if message is None:
        assert code == 0
    else:
        assert code == 2 and message in (ev / "body-audit.log").read_text(encoding="utf-8")


def test_audit_only_cli_entry(ev):
    tools = Path(__file__).resolve().parents[1]
    r = subprocess.run(
        [sys.executable, "-m", "golmok_tools.jaehwan_body", str(ev), "--audit-only"],
        cwd=tools,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        timeout=120,
    )
    assert r.returncode == 0, r.stderr
    log = (ev / "body-audit.log").read_text(encoding="utf-8")
    assert "not-wrapped push-cmd.sh:3 git push" in log and log.endswith("not_wrapped 2\n")
