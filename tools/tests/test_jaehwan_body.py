"""J-37/J-37b: golmok_tools.jaehwan_body builds the mechanical PR-body parts from a synthetic evidence."""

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
        '  3. `rm -rf "$E/mut"; ls ~/.claude/projects/x/memory > "$E/ls.log"`',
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
PURGE = (
    'D="$TMPDIR/jaehwan/J-23"; H=0123abc; { echo "target $D"; '
    'git -C "$W" merge-base --is-ancestor "$H" origin/main; A=$?; echo "ancestor=$A"; '
    'case "$D" in "$TMPDIR/jaehwan/J-"[0-9]*) if [ "$A" = 0 ] && [ "$D" != "$E" ] && [ -d "$D" ]; '
    'then rm -rf "$D"; echo "rm=$?"; else echo "rm=skipped"; fi;; *) echo "rm=skipped";; esac; '
    'if [ -e "$D" ]; then echo "exists=1"; else echo "exists=0"; fi; } > "$E/rm-J-23.log" 2>&1'
)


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


def log(e: Path) -> str:
    return (e / "body-audit.log").read_text(encoding="utf-8")


def add_cmd(e: Path, *lines: str) -> None:
    with (e / "commands.txt").open("a", encoding="utf-8", newline="\n") as f:
        f.write("".join(ln + "\n" for ln in lines))


def add_spec(e: Path, text: str) -> None:
    with (e / "body-spec.toml").open("a", encoding="utf-8", newline="\n") as f:
        f.write(text)


def audit_of(e: Path, *lines: str, task: str = TASK, spec: dict | None = None) -> jb.Audit:
    add_cmd(e, *lines)
    return jb.audit(jb.Evidence(e, spec or {}, task))


def needs(a: jb.Audit) -> dict[str, bool]:
    return {en.key: en.needs_note for en in a.entries}


def entry(a: jb.Audit, key: str) -> list[str]:
    return next(en.text for en in a.entries if en.key == key)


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
    assert jb.segments('sh -c "gh pr view 1"')[0][1] == "sh -c gh pr view 1"


@pytest.mark.parametrize(
    ("line", "want"),
    [
        ('/usr/bin/timeout 130 sh -c "gh pr checks 1 --watch"', [("gh pr checks", "130")]),
        ('sh -c "gh pr checks 1 --watch"', [("gh pr checks", None)]),
        ("/bin/sh -c 'gh pr view 1'", [("gh pr view", None)]),
        ("bash -lc 'git push origin x'", [("git push", None)]),
        ('git -C "$W" lfs pull > "$E/l.log"', [("git lfs pull", None)]),
        ('git --no-pager -C "$W" fetch origin', [("git fetch", None)]),
        ('cd "$W/tools" && .venv/bin/pytest -q', [("pytest", None)]),
        ('cat pytest.ini "$E/pytest-1.log" tests/pytest/x', []),
        ("/usr/bin/timeout -k 5 60 gh pr view 1", [("gh pr view", "60")]),
        ("/usr/bin/timeout 2m curl -sS https://x", [("curl", "120")]),
        (
            '/usr/bin/timeout 600 sh -c \'until [ "$(gh run list --commit "$1")" -ge 2 ]; do sleep 30; done\''
            ' sh "$H"',
            [("gh run list", "600"), ("until", "600")],
        ),
        (
            "sh -c 'gh pr list > a; /usr/bin/timeout 60 gh pr view 1'",
            [("gh pr list", None), ("gh pr view", "60")],
        ),
        ("x=$(gh api repos/a/b)", [("gh api", None)]),
        ('echo "$(gh api repos/a/b)" "$(/usr/bin/timeout 5 date)"', [("gh api", None)]),
        ('gh pr view 1 | /usr/bin/timeout 5 cat > "$E/v.log"', [("gh pr view", None)]),
        ('/usr/bin/timeout 130 sh -c "sleep 120"', []),
    ],
)
def test_net_forms(ev, line, want):
    a = audit_of(ev, line, "  --json number")
    n = len((ev / "commands.txt").read_text(encoding="utf-8").splitlines()) - 1
    got = [(lab, s) for loc, k, lab, s in a.wrapped if loc == "commands.txt" and k == n]
    got += [(lab, None) for loc, k, lab, _ in a.unwrapped if loc == "commands.txt" and k == n]
    assert sorted(got, key=str) == sorted(want, key=str)


@pytest.mark.parametrize(
    ("line", "kind"),
    [
        (PURGE, "rm"),
        ('for f in "$E"/x*; do rm "$f"; done', "rm"),
        ('{ rm -rf "$E/mut"; }', "rm"),
        ('ls "$E" | xargs -n 1 rm -f', "rm"),
        ("sh -c 'rm -rf \"$E/x\"'", "rm"),
        ('/bin/rm -rf "$E/x"', "rm"),
        ('command rm -f "$E/x"', "rm"),
        ('/usr/bin/timeout 5 rm -f "$E/x"', "rm"),
        ('find "$E" -name "*.tmp" -exec rm -f {} +', "rm"),
        ('find "$E" -name x -delete', "rm"),
        ('if true; then eval "$(cat "$E/x")"; fi', "eval"),
        ('{ eval "$x"; }', "eval"),
        ("grep -n -e eval -e 'rm -rf' \"$E/commands.txt\"", None),
        ('echo "rm=$?" > "$E/x.log"', None),
        ("git rm -q x", None),
    ],
)
def test_rm_eval_per_command(ev, line, kind):
    a = audit_of(ev, line)
    kinds = {k.split(":")[0] for k, need in needs(a).items() if k.endswith(":7") and need}
    assert kinds & {"rm", "eval"} == ({kind} if kind else set())


def test_purge_line_refuses_the_negation(ev):
    add_cmd(ev, PURGE, TOOL_LINE)
    notes = NOTES.replace("규칙 1: 규칙 1 일을 했다", "규칙 1: 증거 폴더는 지우지 않았다")
    put(ev / "body-notes.txt", notes + "rm:7: 공통 23의 J-23 폴더 지우기 — rm-J-23.log\nout:7: 같은 줄\n")
    put(ev / "rm-J-23.log", "rm=0\n")
    assert run(ev) == 2
    assert "부정문이 과정 기록 ['rm:7']" in log(ev)


def test_negation_lint_uses_task_given_entries_too(ev):
    a = audit_of(
        ev, 'W="$HOME/projects/golmok-jaehwan"; rm -rf "$E/mut"; ls ~/.claude/projects/x/memory > "$E/ls.log"'
    )
    assert (
        needs(a)["rm:7"] is False and needs(a)["out:7"] is False
    )  # PREFIX is stripped before the task match
    add_cmd(ev, TOOL_LINE)
    put(ev / "body-notes.txt", NOTES.replace("규칙 1: 규칙 1 일을 했다", "규칙 1: rm 으로 지운 것은 없다"))
    assert run(ev) == 2
    assert "부정문이 과정 기록 ['rm:7']" in log(ev)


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
    put(ev / "lost-cmd.sh", "# J-99 never run\necho hi\n/usr/bin/timeout 9 gh pr view 1\ngh pr view 2\n")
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
        "# 안내: 기록만",
    )
    a = jb.audit(jb.Evidence(ev, {}, TASK))
    need = {en.key for en in a.entries if en.needs_note}
    free = {en.key for en in a.entries if not en.needs_note}
    assert {"eval:7", "rm:8", "out:8", "out:9", "out:10", "dup:sha-same.log", "rerun:push-cmd.sh"} <= need
    assert {"nohash:12", "nofile:14", "norec:lost-cmd.sh", "head:nohead-cmd.sh", "fix:18", "nowrap:3"} <= need
    assert {"comment:20", "nowrap:lost-cmd.sh:4"} <= need
    assert {"hashfmt:16", "fix:17"} <= free
    assert not any(k.startswith("nowrap:19") for k in need | free)  # the task text gives this command
    assert entry(a, "fix:17")[1].startswith("  대상 8: rm -rf")
    assert "E=$TMPDIR/jaehwan/J-98" in entry(a, "out:9")[0]
    assert ("lost-cmd.sh", 3, "gh pr view", "9") in a.wrapped
    assert ("lost-cmd.sh", 4, "gh pr view", False) in a.unwrapped  # an unrecorded script still counts
    assert a.errors == []


@pytest.mark.parametrize(
    ("fix", "need"),
    [
        ("# 정정: 1 — 견본", False),
        ("# 정정: 1번 줄은 견본이다", False),
        ("# 정정: 9 — 뒤의 줄", True),
        ("# 정정: 99 — 없는 줄", True),
        ("#정정 1 견본", True),
        ("# 정정: 7 — 정정의 정정", True),
    ],
)
def test_fix_targets(ev, fix, need):
    a = audit_of(ev, "# 정정: 2 — 앞 정정", fix, "ls")
    assert needs(a)["fix:8"] is need
    if "99" in fix:
        assert entry(a, "fix:8")[1] == "  대상 99: (없는 줄)"


def test_writes_and_reruns(ev):
    put(ev / "w-cmd.sh", '# J-99 w\nprintf a > "$E/w.log"\n')
    h = sha(ev / "w-cmd.sh")
    a = audit_of(
        ev,
        'printf a >> "$E/app.log"',
        'printf b >> "$E/app.log"',
        'echo t | tee "$E/t.log"',
        'echo t | tee "$E/t.log"',
        'echo t | tee -a "$E/ta.log"',
        'echo t | tee -a "$E/ta.log"',
        'printf a > "$E/t4$p-actual.txt"',
        'printf b > "$E/t4$p-actual.txt"',
        'echo 0 > "$E/checklist.diff"',
        'echo 0 > "$E/checklist.diff"',
        'sh "$E/w-cmd.sh"',
        f"{h}  w-cmd.sh",
        'sh "$E/w-cmd.sh"',
        f"{h}  w-cmd.sh",
    )
    keys = set(needs(a))
    assert {"dup:t.log", "dup:t4$p-actual.txt", "rerun:w-cmd.sh"} <= keys
    assert not keys & {"dup:app.log", "dup:ta.log", "dup:checklist.diff", "dup:w.log"}


def test_hash_line_forms(ev):
    s = ev / "push-cmd.sh"
    a = audit_of(
        ev,
        'sh "$E/push-cmd.sh"',
        f"{sha(s)}  /x/jaehwan/J-99/push-cmd.sh",
        'zsh "$E/push-cmd.sh"',
        f"{sha(s)}  push-cmd.sh",
        'sh "$E"/push-cmd.sh',
        f"{sha(s)}  push-cmd.sh",
        f"{sha(s)}  push-cmd.sh",
    )
    k = needs(a)
    assert k["hashfmt:8"] is False and k["runfmt:9"] and k["runfmt:11"] and k["hashonly:13"]
    assert a.errors == []
    a = audit_of(ev, 'sh "$E/push-cmd.sh"', f"{sha(s)}  pull-cmd.sh")
    assert a.errors == ["commands.txt 15: 해시 줄 이름 pull-cmd.sh != push-cmd.sh"]


def test_outside_paths(ev):
    put(ev / "a-cmd.sh", '# J-99 a\nls "$HOME/golmok_data/x" > "$E/a.log"\n')
    put(ev / "b-cmd.sh", '# J-99 b\nls "$HOME/golmok_data/x" > "$E/b.log"\n')
    lines = [
        'grep -c -F "$HOME" "$E/pr-body.md" > "$E/home-path.log"',
        'ls "$W/../golmok/docs" > "$E/l1.log"',
        'cd "$W" && ls ../golmok > "$E/l2.log"',
        "ls /opt/homebrew/bin /etc/hosts",
    ]
    a = audit_of(ev, *lines)
    k = needs(a)
    assert "out:7" not in k
    assert "$W/../golmok/docs" in entry(a, "out:8")[0] and "../golmok" in entry(a, "out:9")[0]
    assert "/opt/homebrew/bin · /etc/hosts" in entry(a, "out:10")[0]
    assert "out:a-cmd.sh:2" in k and "out:b-cmd.sh:2" not in k  # the same paths are one entry
    assert "  같은 경로: b-cmd.sh:2" in entry(a, "out:a-cmd.sh:2")
    a = jb.audit(jb.Evidence(ev, {"allow_paths": ["$HOME/golmok_data"]}, TASK))
    assert not any(key.startswith("out:a-cmd.sh") for key in needs(a))


def test_rec_files(ev):
    put(ev / "rec-l1.txt", 'ls "$E" > "$E/r1.log"\n')
    put(ev / "rec-l3.txt", 'curl -sS https://x > "$E/r3.log"\n# 안내\n')
    put(ev / "rec-l4.txt", 'ls "$E" > "$E/r4.log"')
    put(ev / "rec-l5.txt", 'ls "$E" > "$E/r5.log"\n')
    put(ev / "rec-l6.txt", 'ls "$E" > "$E/r5.log"\n')
    a = audit_of(ev, 'ls "$E" > "$E/r1.log"', 'ls "$E" > "$E/r1.log"', 'ls "$E" > "$E/r5.log"')
    k = needs(a)
    assert k["rerun:rec-l1.txt"] and k["recgap:2"] and k["rec:rec-l3.txt"] and k["rec:rec-l4.txt"]
    assert k["rec:rec-l6.txt"] and "rec:rec-l5.txt" not in k and "rec:rec-l1.txt" not in k
    assert (
        "# 줄이 있다" in entry(a, "rec:rec-l3.txt")[0] and "끝 줄바꿈 없음" in entry(a, "rec:rec-l4.txt")[0]
    )
    assert k["nowrap:rec-l3.txt:1"]  # a rec file that never reached commands.txt is still audited
    assert jb.rec_check(jb.Evidence(ev, {}, TASK)) == ["rec-l3.txt not-run", "rec-l4.txt no-final-newline"]


def test_continuation_joins_lines(ev):
    a = audit_of(ev, "/usr/bin/timeout 60 \\", '  gh pr view 1 > "$E/v.log"')
    assert ("commands.txt", 7, "gh pr view", "60") in a.wrapped
    assert not [u for u in a.unwrapped if u[0] == "commands.txt" and u[1] == 8]


def test_keyed_note_with_dollar_name(ev):
    add_cmd(ev, 'printf a > "$E/t4$p-actual.txt"', 'printf b > "$E/t4$p-actual.txt"', TOOL_LINE)
    put(ev / "body-notes.txt", NOTES + "dup:t4$p-actual.txt: 같은 꼴의 이름에 두 번 썼다 — fetch.log\n")
    assert run(ev) == 0, log(ev)
    assert "- dup:t4$p-actual.txt: 같은 꼴의 이름에 두 번 썼다 — fetch.log" in body(ev)


def test_hash_mismatch_is_refused(ev):
    put(ev / "push-cmd.sh", "# J-99 push\necho changed after the run\n")
    assert run(ev) == 2
    assert not (ev / "pr-body.md").exists()
    assert "해시가 지금 파일과 다르다" in log(ev)


def test_build_two_phases(ev, capsys):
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
    assert f"```text\n{sha(ev / 'push-cmd.sh')}  push-cmd.sh\n```\n\n{jb.HASH_NOTE}\n" in text
    assert "- push-cmd.sh:" not in text and "```sh" not in text
    checklist = text.split("## 제출 전 점검표\n", 1)[1]
    assert len([ln for ln in checklist.splitlines() if ln.startswith("- 규칙 ")]) == 12
    assert f"글자 {len(text)}" in capsys.readouterr().out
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


def test_scripts_paste_and_rec_lists(ev):
    put(ev / "lost-cmd.sh", "# J-99 never run\necho hi\n")
    put(ev / "rec-l1.txt", "ls\n")
    put(ev / "rec-l2.txt", "pwd\n")
    add_cmd(ev, "ls", TOOL_LINE)
    put(ev / "body-notes.txt", NOTES + "norec:lost-cmd.sh: 만들고 돌리지 않았다 — fetch.log\n"
        "rec:rec-l2.txt: 쓰고 돌리지 않았다 — fetch.log\n")  # fmt: skip
    assert run(ev) == 0
    text = body(ev)
    assert "- 만들었지만 돌리지 않은 스크립트: lost-cmd.sh" in text
    assert f"```text\n{sha(ev / 'rec-l1.txt')}  rec-l1.txt\n{sha(ev / 'rec-l2.txt')}  rec-l2.txt\n```" in text
    assert "- rec 파일 확인: rec-l2.txt not-run" in text and "rec-l1.txt not-run" not in text
    assert run(ev, "--scripts", "paste") == 0
    assert "- push-cmd.sh:\n\n```sh\n# J-99 push\n" in body(ev) and jb.HASH_NOTE not in body(ev)


def test_unmet_and_rerun_file(ev):
    put(ev / "checks-count-2.log", "1\n16\n")
    assert run(ev) == 3
    assert "- (b) **미충족** — 기대와 다른 것: checks-count-2.log 1번째 줄 1(기대 0)" in body(ev)


@pytest.mark.parametrize(("verdict", "code"), [("충족", 0), ("미충족", 3)])
def test_override_line(ev, verdict, code):
    put(ev / "checks-count.log", "1\n16\n")
    add_spec(
        ev, f'[[override]]\nid = "b"\nverdict = "{verdict}"\nruling = "pending 한 행은 run API success"\n'
    )
    assert run(ev) == code
    shown = "**미충족**(영록 판정)" if code else "충족(영록 판정)"
    assert (
        f"- (b) {shown} — pending 한 행은 run API success — 검사 미충족: checks-count.log 1번째 줄 1(기대 0)"
        in body(ev)
    )


@pytest.mark.parametrize(
    ("chk", "ok", "actual"),
    [
        ({"f": "fetch.log", "last": "exit=0"}, True, "fetch.log 끝 줄 exit=0"),
        ({"f": "fetch.log", "last": "exit=1"}, False, "fetch.log 끝 줄 exit=0"),
        ({"f": "fetch.log", "first_prefix": "exit"}, True, "fetch.log 첫 줄 exit=0"),
        ({"f": "fetch.log", "first_prefix": "x"}, False, "fetch.log 첫 줄 exit=0"),
        ({"f": "empty.log", "empty": True}, True, "empty.log 빈 파일"),
        ({"f": "fetch.log", "empty": True}, False, "fetch.log 7바이트"),
        ({"f": "two.log", "line": 2, "empty": True}, True, "two.log 2번째 줄 빈 줄"),
        ({"f": "two.log", "line": 1, "empty": True}, False, "two.log 1번째 줄 1바이트"),
        ({"f": "sha-same.log", "ge": 1}, True, "sha-same.log 1"),
        ({"f": "sha-same.log", "ge": 2}, False, "sha-same.log 1"),
        ({"f": "fetch.log", "ge": 0}, False, "fetch.log exit=0"),
        ({"f": "fetch.log", "contains": "exit"}, True, "fetch.log에 exit 1줄"),
        ({"f": "fetch.log", "contains": "zzz"}, False, "fetch.log에 zzz 0줄"),
        ({"f": "sha-same.log", "eq": 1}, True, "sha-same.log 1"),
        ({"f": "sha-same.log", "last": 1}, True, "sha-same.log 끝 줄 1"),
        ({"f": "fetch.log", "exists": True}, True, "fetch.log 있음"),
    ],
)
def test_judge_ops(ev, chk, ok, actual):
    put(ev / "empty.log", "")
    put(ev / "two.log", "x\n\n")
    got = jb.judge(ev, chk, "a")
    assert got[:2] == (ok, actual)


def test_p_mismatch_is_refused(ev):
    put(ev / "checklist.diff", "1c1\nexit=1\n")
    put(ev / "ph-unfilled.log", "0\n")
    put(ev / "home-path.log", "0\n")
    assert run(ev) == 2
    assert "(c) 공통 (P)의 근거가 기대와 다르다: checklist.diff 1c1·exit=1(기대 exit=0)" in log(ev)


def bad_spec(old: str, new: str):
    def change(e: Path) -> None:
        assert SPEC.count(old) == 1
        put(e / "body-spec.toml", SPEC.replace(old, new))

    return change


def no_p_unfilled(e: Path) -> None:
    """Without a (P) criterion only the rule-12 line reads ph-unfilled.log."""
    put(e / "task.txt", TASK.replace("  - (c) PR 본문: 공통 완료 기준 (P).\n", ""))
    put(e / "body-spec.toml", SPEC.split('[[criterion]]\nid = "c"')[0])
    put(e / "ph-unfilled.log", "2\n")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda e: (e / "sha-same.log").unlink(), "근거 파일 없음: sha-same.log"),
        (lambda e: (e / "fetch.log").unlink(), "(a) 근거 파일 없음: fetch.log"),
        (lambda e: add_cmd(e, "ls"), "마지막 기록이 이 도구"),
        (lambda e: add_cmd(e, 'cmp "$E/x.py" tools/golmok_tools/jaehwan_body.py'), "마지막 기록이 이 도구"),
        (lambda e: put(e / "body-spec.toml", SPEC.replace('id = "c"', 'id = "d"')), "spec criterion id"),
        (lambda e: put(e / "body-spec.toml", "target_logs = []\n" + SPEC), "모르는 키"),
        (lambda e: put(e / "body-spec.toml", SPEC + "pp = true\n"), "criterion 표에 모르는 키"),
        (lambda e: put(e / "body-spec.toml", SPEC + "[[criterion\n"), "TOMLDecodeError"),
        (bad_spec('f = "fetch.log", last', "f = 5, last"), "f는 파일 이름이나"),
        (bad_spec('last = "exit=0"', "last = true"), "last의 값은 문자열"),
        (bad_spec('last = "exit=0"', "contains = []"), "contains의 값은 문자열"),
        (bad_spec('eq = "1"', 'ge = "abc"'), "ge의 값은 0 이상의 정수"),
        (bad_spec('eq = "1"', "ge = true"), "ge의 값은 0 이상의 정수"),
        (bad_spec('eq = "1"', "empty = false"), "empty의 값은 true뿐"),
        (bad_spec('eq = "1"', "exists = false"), "exists의 값은 true뿐"),
        (bad_spec("line = 1", "line = 0"), "line은 1 이상의 정수"),
        (bad_spec("line = 1", "line = 3"), "(b) checks-count.log에 3번째 줄이 없다(2줄)"),
        (bad_spec('size_list = ["fetch.log"]', 'size_list = "fetch.log"'), "size_list는 문자열 목록"),
        (bad_spec('file = "sha-same.log"', "file = 3"), "result의 file은"),
        (bad_spec('id = "a"', 'id = "ab"'), "영문 소문자 한 글자"),
        (bad_spec("p = true", 'p = "yes"'), "p는 true나 false"),
        (bad_spec('checks = [{f = "home-path.log", eq = "0"}]', 'checks = "x"'), "checks는 검사 목록"),
        (bad_spec("e_def = '$TMPDIR/jaehwan/J-99'", "e_def = '$TMPDIR/jaehwan/J-98'"), "spec e_def"),
        (
            lambda e: add_spec(e, '[[override]]\nid = "b"\nverdict = "부분 충족"\nruling = "x"\n'),
            "verdict는 충족",
        ),
        (
            lambda e: add_spec(e, '[[override]]\nid = "b"\nverdict = "충족"\nruling = " "\n'),
            "ruling은 비지 않아",
        ),
        (
            lambda e: add_spec(e, '[[override]]\nid = "z"\nverdict = "충족"\nruling = "x"\n'),
            "override id ['z']",
        ),
        (
            lambda e: add_spec(e, '[[override]]\nid = "c"\nverdict = "충족"\nruling = "x"\n'),
            "공통 (P) 기준은",
        ),
        (
            lambda e: add_spec(e, '[[override]]\nid = "b"\nverdict = "충족"\nruling = "x"\n' * 2),
            "override (b)가 두 번",
        ),
        (lambda e: put(e / "body-notes.txt", NOTES.replace("요약 한 줄", "요약 <n> 한 줄")), "자리표시 글자"),
        (lambda e: put(e / "body-notes.txt", NOTES.replace("규칙 11: ", "규칙 13: ")), "규칙 11 줄이 없다"),
        (
            lambda e: put(e / "body-notes.txt", NOTES.replace("@일탈", "규칙 5: 직접 쓴 줄\n@일탈")),
            "도구가 쓰는 줄",
        ),
        (
            lambda e: put(e / "body-notes.txt", NOTES.replace("@일탈", "규칙 4: 한 번 더\n@일탈")),
            "body-notes.txt:18 @점검표 규칙 4: 도구가 쓰는 줄이거나 겹치거나",
        ),
        (
            lambda e: put(e / "body-notes.txt", NOTES.replace("nowrap:3: ", "nowrap:4: ")),
            "설명 없음: nowrap:3",
        ),
        (
            lambda e: put(e / "body-notes.txt", NOTES + "eval:9: 없는 키\n"),
            "@일탈의 키가 과정 기록에 없다: eval:9",
        ),
        (lambda e: put(e / "body-notes.txt", NOTES + "@메모\n글\n"), "모르는 머리 ['메모']"),
        (no_p_unfilled, "ph-unfilled.log가 0이 아니다"),
        (lambda e: add_cmd(e, "```", TOOL_LINE), "commands.txt: 펜스처럼 시작하는 줄"),
        (lambda e: put(e / "sha-same.log", "~~~\n"), "sha-same.log: 펜스처럼 시작하는 줄"),
        (lambda e: put(e / "lost-cmd.sh", "# J-99 x\n```\n"), "lost-cmd.sh: 펜스처럼 시작하는 줄"),
        (lambda e: put(e / "rec-l1.txt", "~~~\n"), "rec-l1.txt: 펜스처럼 시작하는 줄"),
        (lambda e: (e / "lost-cmd.sh").write_bytes(b"# J-99\n\xff\n"), "lost-cmd.sh: UTF-8로 읽을 수 없다"),
        (lambda e: (e / "dir-cmd.sh").mkdir(), "dir-cmd.sh: 파일이 아니다"),
    ],
)
def test_refusals(ev, change, message):
    put(ev / "pr-body.md", "old draft\n")
    change(ev)
    assert run(ev) == 2
    assert not (ev / "pr-body.md").exists()  # a refusal leaves no draft, not even an old one
    text = log(ev)
    assert "REFUSED " in text and message in text.split("REFUSED ", 1)[1]


def test_unexpected_error_is_a_refusal(ev, monkeypatch):
    def boom(_ev):
        raise RuntimeError("boom")

    monkeypatch.setattr(jb, "audit", boom)
    assert run(ev) == 2
    assert log(ev) == "REFUSED RuntimeError: boom\n"


def test_last_record_may_be_a_script_that_runs_the_tool(ev):
    s = put(ev / "body-cmd.sh", '# J-99 body\nW="$HOME/projects/golmok-jaehwan"; E="$TMPDIR/jaehwan/J-99"\n'
            + TOOL_LINE + "\n")  # fmt: skip
    add_cmd(ev, 'sh "$E/body-cmd.sh"', f"{sha(s)}  body-cmd.sh")
    assert run(ev) == 0


def test_criteria_start_is_a_prefix(ev):
    put(ev / "task.txt", TASK.replace("- **완료 기준**:", "- **완료 기준**(각 줄은 충족·미충족):"))
    assert run(ev) == 0


@pytest.mark.parametrize(
    ("section", "line", "message"),
    [
        ("점검표", "규칙 1: 규칙 1 일을 했다 — extract-total.log", "근거 파일 없음 extract-total.log"),
        ("점검표", "규칙 1: 값은 완료 보고로 보낸다 — fetch.log", "과거형이 아닌 말"),
        ("점검표", "규칙 1: 모든 명령을 감쌌다 — fetch.log", "'모든'에 'N개 중 N개'"),
        ("점검표", "규칙 1: 일곱 줄 7개 중 7개, 모든 명령을 감쌌다 — fetch.log", None),
        ("점검표", "규칙 1: eval로 돌린 명령은 없다 — fetch.log", "부정문이 과정 기록 ['eval:7']"),
        ("요약", "시험 과제의 요약 — 결과는 나중에 붙인다.", "body-notes.txt:2 @요약 과거형이 아닌 말"),
        ("요약", "모든 명령을 감쌌다.", "@요약 '모든'에"),
        ("결과", "값은 extract-total.log에 있다.", "@결과 근거 파일 없음"),
        ("미확인", "- 모든 CI 행은 보지 않았다.", "@미확인 '모든'에"),
        ("미확인", "- Windows 행은 나중에 본다.", "@미확인 과거형이 아닌 말"),
        ("미확인", "- 확인할 명령의 출력 future.log는 아직 없다.", None),
        ("병합", "병합하는 쪽이 런북 줄을 적는다 — next.log", None),
        ("병합", "eval로 돌린 명령은 없다", "@병합 부정문이"),
    ],
)
def test_notes_lint(ev, section, line, message):
    add_cmd(ev, 'eval "$(cat "$E/x-cmd.txt")"', TOOL_LINE)
    notes = NOTES + "eval:7: 견본 eval\n"
    if section == "점검표":
        notes = notes.replace("규칙 1: 규칙 1 일을 했다 — fetch.log", line)
    elif section == "결과":
        notes = notes.replace("@미확인", f"@결과\n{line}\n@미확인")
    else:
        heads = {"요약": "시험 과제의 요약 한 줄.", "미확인": "- 없음(시험).", "병합": "@병합\n없음"}
        old = heads[section]
        notes = notes.replace(old, line if section != "병합" else f"@병합\n{line}")
    put(ev / "body-notes.txt", notes)
    code = run(ev)
    if message is None:
        assert code == 0, log(ev)
    else:
        assert code == 2 and message in log(ev)


def test_audit_only_reads_the_spec(ev):
    add_cmd(ev, 'ls "$HOME/golmok_data/x" > "$E/a.log"')
    assert jb.main([str(ev), "--audit-only"]) == 0 and "[out:7]" in log(ev)
    put(ev / "body-spec.toml", 'allow_paths = ["$HOME/golmok_data"]\n' + SPEC)
    assert jb.main([str(ev), "--audit-only"]) == 0 and "[out:7]" not in log(ev)
    put(ev / "body-spec.toml", "ge = 1\n")
    assert jb.main([str(ev), "--audit-only"]) == 2 and "spec에 모르는 키 ['ge']" in log(ev)
    (ev / "body-spec.toml").unlink()
    assert jb.main([str(ev), "--audit-only"]) == 0
    assert jb.main([str(ev), "--audit-only", "--spec", str(ev / "none.toml")]) == 2


def test_help_lists_exit_codes(capsys):
    with pytest.raises(SystemExit):
        jb.main(["--help"])
    out = capsys.readouterr().out
    assert "Exit codes:" in out and "  3  draft written with at least one 미충족 line" in out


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
    text = log(ev)
    assert "not-wrapped push-cmd.sh:3 git push" in text and text.endswith("not_wrapped 2\n")
