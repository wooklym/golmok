"""Mechanical parts of a 재환 PR body, built from the evidence folder (J-37, standard library only).

Usage (from tools/):

    python -m golmok_tools.jaehwan_body <E> [--audit-only] [--spec F] [--notes F] [--out F] [--rules F]

<E> is the task's evidence folder. The tool reads E/commands.txt, every E/*-cmd.sh, E/task.txt, the
spec file the task section gives (default E/body-spec.toml) and the hand-written notes (default
E/body-notes.txt). It writes E/body-audit.log always and, unless --audit-only, the draft E/pr-body.md
(## 요약 up to ## 제출 전 점검표; the placeholder table and the signature stay with ph.awk).

Exit codes: 0 written; 2 refused (body-audit.log says why, no draft); 3 draft written with 미충족 lines.
"""

from __future__ import annotations

import argparse
import fnmatch
import glob
import hashlib
import os
import re
import sys
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

TOOL = "jaehwan_body"
RULES_GLOB = ".claude/projects/*golmok/memory/jaehwan-working-rules.md"
DEFAULT_W = "$HOME/projects/golmok-jaehwan"
DEFAULT_ALLOW = ("$TMPDIR/claude", "$HOME/" + RULES_GLOB)
# Files the common subsection reruns under the same name (checks after a body edit).
COMMON_REWRITE = frozenset(
    "rules-path.log rules-path-count.log rule-count.log checklist-lines.log checklist.diff timeout.awk "
    "timeout-count.log timeout-audit.log timeout-audit-cmd.log timeout-audit.rc ph.tsv ph-table.md "
    "ph-unfilled.log pr-body.md pr-body-final.md pr-edit.log pr-edit.rc posted-body.md ph-posted.tsv "
    "ph-posted-table.md ph-posted-unfilled.log ph-table.diff signature-last.log home-path.log "
    "body-quotes.txt tsv-quotes.txt quotes-missing.log quotes-check.log body-numbers.txt "
    "numbers-check.log result-prose.txt quotes.rc body-build.log body-build.rc body-audit.log".split()
)
SPEC_KEYS = frozenset(
    "task w_def e_def allow_paths rewrite_ok changed_files checks_files size_list result criterion "
    "override criteria_start".split()
)
TABLE_KEYS = {"result": {"file"}, "criterion": {"id", "checks", "p"}, "override": {"id", "verdict", "ruling"}}
OPS = ("eq", "last", "first_prefix", "empty", "exists", "ge", "contains")
NET = re.compile(
    r"(?<![\w./-])(git(?:\s+-[Cc]\s+\S+)*\s+(?:fetch|push|pull|clone|ls-remote)"
    r"|gh\s+[a-z][\w-]*(?:\s+[a-z][\w-]*(?=\s|$))?|pytest|curl|wget|until)(?![\w-])"
)
TIMEOUT = re.compile(r"/usr/bin/timeout\s+(\d+)")
HASH = re.compile(r"^([0-9a-f]{64})(?:\s+(\S+))?$")
HASH_CMD = re.compile(
    r'^\(?(?:cd "\$E" && )?shasum -a 256 "?(?:\$E/)?[\w.@+-]+-cmd\.sh"?\)?(?: >> "\$E/commands\.txt")?$'
)
SH_RUN = re.compile(r'(?:^|[;&]\s*)sh "\$\{?(\w+)\}?/([\w.@+-]+-cmd\.sh)"')
ASSIGN = re.compile(r'(?:^|[;&]\s*)([A-Za-z_]\w*)="([^"]*)"')
PREFIX = re.compile(r'^(?:\s*[A-Za-z_]\w*="[^"]*";)+\s*')
WRITE = re.compile(r'(?<![>&\d])(?:\d)?>(?![>&])\s*"?\$\{?([A-Za-z_]\w*)\}?"?/([\w.@+-]+)')
TEE = re.compile(r'\btee\s+(?!-a)"?\$\{?([A-Za-z_]\w*)\}?"?/([\w.@+-]+)')
PATHS = (
    re.compile(
        r'"((?:\$HOME|\$\{HOME\}|\$TMPDIR|\$\{TMPDIR\}|~(?=/)|/(?:Users|private|var|tmp|Volumes))[^"]*)"(?!/)'
    ),
    re.compile(r'"\$HOME"(/[^\s"\';|&()<>]*)'),
    re.compile(
        r'(?<![\w$/."-])((?:\$HOME|\$\{HOME\}|\$TMPDIR|\$\{TMPDIR\}|~)/[^\s"\';|&()<>]*'
        r"|/(?:Users|private|var|tmp|Volumes)/[^\s\"';|&()<>]*)"
    ),
)
CITED = re.compile(
    r"(?<![\w/.-])([\w@+][\w.@+-]*\.(?:log|rc|diff|txt|tsv|md|sh|json|csv|awk|ini|toml))(?![\w/-])"
)
FUTURE = (
    "예정",
    "하겠",
    "할 것",
    "나중에",
    "붙인다",
    "보낸다",
    "돌린다",
    "적는다",
    "채운다",
    "부분 충족",
    "완료 보고로",
)
ABSOLUTE = ("모든", "모두", "전부", "항상", "어떤 경로든", "첫 실행부터")
COUNTED = re.compile(r"\d+\s*(?:개|곳|줄|건|행|회|번)\s*중\s*\d+")
NEGATION = ("없다", "없었다", "없음", "않았다", "않음", "0건", "0곳")
NEG_KINDS = {
    "eval": ("eval",),
    "rm": ("rm ", "지웠", "지우", "삭제"),
    "out": ("밖",),
    "dup": ("덮어", "같은 이름"),
}
PLACEHOLDER = re.compile(r"<[^<>]+>|\[\]")
EMAIL = re.compile(r"<[^<> @]+@[^<> @]+>")
SIGNATURE = "작성: 재환(로컬 LLM, qwen3.8-flash-next / LM Studio)"
P_TODO = "- ({c}) 공통 완료 기준 (P): 아직 안 함 — checklist.diff·ph-unfilled.log"
P_DONE = (
    "- ({c}) 초안 부분 충족 — checklist.diff exit=0, ph-unfilled.log 0. "
    "pr-edit.rc·ph-posted-unfilled.log·ph-table.diff·signature-last.log는 "
    "이 본문을 게시한 뒤에 생기는 파일이라 본문에 쓰지 않는다(완료 보고 메시지의 몫)"
)
R12_TODO = "- 규칙 12: 자리표시 분류는 아직 안 함 — ph-unfilled.log"
R12_DONE = (
    "- 규칙 12: 초안의 자리표시 분류 미채움이 0이었다 — ph-unfilled.log. "
    "게시본 다시 읽기는 게시 뒤의 일이라 이 본문 밖(완료 보고 메시지)의 몫이다"
)


class Refused(Exception):
    """The evidence or the inputs disagree; no draft is written."""


@dataclass
class Entry:
    key: str
    text: list[str]
    needs_note: bool


@dataclass
class Audit:
    entries: list[Entry] = field(default_factory=list)
    wrapped: list[tuple[str, int, str, str]] = field(default_factory=list)  # loc, line, label, seconds
    unwrapped: list[tuple[str, int, str, bool]] = field(default_factory=list)  # loc, line, label, verbatim
    scripts: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def expand(p: str) -> str:
    home = os.environ.get("HOME") or str(Path.home())
    tmp = os.environ.get("TMPDIR") or tempfile.gettempdir()
    p = re.sub(r"^~(?=/|$)", lambda _: home, p)
    p = p.replace("${HOME}", home).replace("$HOME", home).replace("${TMPDIR}", tmp).replace("$TMPDIR", tmp)
    return os.path.normcase(os.path.realpath(p))


def under(p: str, root: str) -> bool:
    return p == root or p.startswith(root.rstrip(os.sep) + os.sep)


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def segments(line: str) -> list[tuple[str, str]]:
    """Split a shell line at unquoted ; && || | &. Returns (raw text, scan text) per segment.

    The scan text drops single-quoted strings (grep patterns, printf records) except the script of
    sh/bash/zsh -c, and stops at an unquoted comment.
    """
    out: list[tuple[str, str]] = []
    scan: list[str] = []
    start = i = 0
    quote = ""
    keep = False
    dq = 0
    while i < len(line):
        c = line[i]
        if quote == "'":
            if c == "'":
                quote = ""
            elif keep:
                scan.append(c)
            i += 1
            continue
        if c == "\\" and i + 1 < len(line):
            scan.append(line[i : i + 2])
            i += 2
            continue
        if quote == '"':
            if c == '"':
                quote = ""
                if "$(" not in "".join(scan[dq:]):
                    del scan[dq:]  # a literal string (pgrep/grep pattern), not a command
                scan.append(c)
            else:
                scan.append(c)
            i += 1
            continue
        if c == "'":
            quote, keep = "'", bool(re.search(r"(?:^|\s)(?:sh|bash|zsh) -c\s*$", "".join(scan)))
            i += 1
            continue
        if c == '"':
            quote, dq = '"', len(scan) + 1
            scan.append(c)
            i += 1
            continue
        if c == "#" and (i == 0 or line[i - 1] in " \t;&|("):
            break
        sep = next((s for s in ("&&", "||", ";", "|", "&") if line.startswith(s, i)), "")
        if sep and not (sep == "&" and i > 0 and line[i - 1] in "<>"):
            out.append((line[start:i], "".join(scan)))
            scan, i = [], i + len(sep)
            start = i
            continue
        scan.append(c)
        i += 1
    out.append((line[start:i], "".join(scan)))
    return [(r.strip(), s) for r, s in out if r.strip()]


class Evidence:
    def __init__(self, e: Path, spec: dict, task_text: str):
        self.e = e
        self.spec = spec
        self.task = task_text
        self.e_path = os.path.normcase(os.path.realpath(e))
        self.w_path = expand(spec.get("w_def", DEFAULT_W))
        e_def = spec.get("e_def")
        if e_def is not None and expand(e_def) != self.e_path:
            raise Refused(f"spec e_def {e_def!r}는 {e}가 아니다")
        self.allow = [expand(a) for a in (*DEFAULT_ALLOW, *spec.get("allow_paths", []))]
        self.rewrite_ok = COMMON_REWRITE | set(spec.get("rewrite_ok", []))
        cmd = e / "commands.txt"
        if not cmd.is_file() or cmd.stat().st_size == 0:
            raise Refused("commands.txt가 없거나 비었다")
        self.commands = read_lines(cmd)
        self.scripts = {p.name: read_lines(p) for p in sorted(e.glob("*-cmd.sh"))}

    def verbatim(self, raw: str) -> bool:
        body = PREFIX.sub("", raw).strip()
        return bool(self.task) and len(body) >= 8 and body in self.task

    def aliases(self, line: str) -> tuple[dict[str, str], list[str]]:
        roots = {"E": self.e_path, "W": self.w_path}
        other = []
        for name, value in ASSIGN.findall(line):
            if "/" not in value:
                continue
            p = expand(value)
            if p in (self.e_path, self.w_path):
                roots[name] = p
            else:
                roots.pop(name, None)
                if name in ("E", "W"):
                    other.append(f"{name}={value}")
        return roots, other

    def outside(self, line: str) -> list[str]:
        roots, other = self.aliases(line)
        found = list(other)
        for rx in PATHS:
            for m in rx.finditer(line):
                tok = m.group(1)
                if rx is PATHS[1]:
                    tok = "$HOME" + tok
                p = expand(tok)
                if any(under(p, r) for r in roots.values()):
                    continue
                if any(fnmatch.fnmatch(p, a) or under(p, a) for a in self.allow):
                    continue
                if tok not in found:
                    found.append(tok)
        return found


def audit(ev: Evidence) -> Audit:
    a = Audit()
    cmd = ev.commands
    writes: dict[str, list[tuple[int, str]]] = {}
    runs: dict[str, list[int]] = {}

    seen: set[tuple[str, int, int]] = set()

    def note(key: str, text: list[str], needs: bool) -> None:
        if all(en.key != key for en in a.entries):
            a.entries.append(Entry(key, text, needs))

    def scan_line(loc: str, n: int, line: str, origin: int, via: str) -> None:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            return
        verb = ev.verbatim(stripped)
        tag = f"{loc}:{n}" if loc != "commands.txt" else str(n)
        for j, (raw, scan) in enumerate(segments(stripped)):
            m = NET.search(scan)
            if not m or (loc, n, j) in seen:
                continue
            seen.add((loc, n, j))
            label = re.sub(r"\s+-[Cc]\s+\S+", "", m.group(1))
            t = TIMEOUT.search(scan[: m.start()])
            if t:
                a.wrapped.append((loc, n, label, t.group(1)))
            else:
                v = verb or ev.verbatim(raw)
                a.unwrapped.append((loc, n, label, v))
                if not v:
                    note(f"nowrap:{tag}", [f"{tag} {label}: /usr/bin/timeout 없음", "  " + raw], True)
        if re.search(r"(?:^|[;&|(]\s*)eval\s", stripped):
            note(f"eval:{tag}", [f"{tag} {stripped}"], not verb)
        if re.search(r"(?:^|[;&|(]\s*)rm\s", stripped):
            note(f"rm:{tag}", [f"{tag} {stripped}"], not verb)
        out = ev.outside(stripped)
        if out:
            note(f"out:{tag}", [f"{tag} " + " · ".join(out), "  " + stripped], not verb)
        roots, _ = ev.aliases(stripped)
        for rx in (WRITE, TEE):
            for var, name in rx.findall(stripped):
                if roots.get(var) == ev.e_path or (var not in roots and var == "E"):
                    writes.setdefault(name, []).append((origin, via))

    for n, line in enumerate(cmd, 1):
        s = line.strip()
        if s.startswith("#"):
            m = re.match(r"#\s*정정:\s*(\d+)", s)
            if s.startswith("# 정정") and not m:
                note(f"fix:{n}", [f"{n} {s}", "  대상 줄 번호가 없다"], True)
            elif m:
                t = int(m.group(1))
                ok = 1 <= t < n and not cmd[t - 1].lstrip().startswith("#")
                body = [f"{n} {s}", f"  대상 {t}: {cmd[t - 1] if 1 <= t <= len(cmd) else '(없는 줄)'}"]
                note(f"fix:{n}", body, not ok)
            else:
                note(f"comment:{n}", [f"{n} {s}"], False)
            continue
        if HASH.match(s) or HASH_CMD.match(s):
            continue
        runm = SH_RUN.search(s)
        if runm and ev.aliases(s)[0].get(runm.group(1)) == ev.e_path:
            name = runm.group(2)
            runs.setdefault(name, []).append(n)
            nxt = cmd[n].strip() if n < len(cmd) else ""
            h = HASH.match(nxt)
            if name not in ev.scripts:
                note(f"nofile:{n}", [f"{n} {s}: {name}가 지금 없다"], True)
            elif not h:
                note(f"nohash:{n}", [f"{n} {s}: 다음 줄이 해시 값이 아니다 — {nxt[:80]}"], True)
            else:
                got = hashlib.sha256((ev.e / name).read_bytes()).hexdigest()
                if h.group(1) != got:
                    a.errors.append(f"commands.txt {n + 1}: {name} 해시가 지금 파일과 다르다({got[:12]})")
                if h.group(2) is None:
                    note(f"hashfmt:{n + 1}", [f"{n + 1} 해시 값만 있고 파일 이름이 없다({name})"], False)
                elif h.group(2) != name:
                    a.errors.append(f"commands.txt {n + 1}: 해시 줄 이름 {h.group(2)} != {name}")
            if name in ev.scripts:
                for k, sl in enumerate(ev.scripts[name], 1):
                    scan_line(name, k, sl, n, name)
            continue
        scan_line("commands.txt", n, line, n, "")

    for name, lines in ev.scripts.items():
        a.scripts.append(name)
        if name not in runs:
            note(f"norec:{name}", [f"{name}: commands.txt에 실행 기록이 없다"], True)
            for k, sl in enumerate(lines, 1):
                scan_line(name, k, sl, -1, name)
        if not (lines and lines[0].startswith("# J-")):
            note(f"head:{name}", [f"{name}: 첫 줄이 '# J-'로 시작하지 않는다"], True)
        if any(sl.startswith(("```", "~~~")) for sl in lines):
            a.errors.append(f"{name}: 펜스처럼 시작하는 줄이 있다")
    for name, lines_ in runs.items():
        if len(lines_) > 1:
            note(
                f"rerun:{name}",
                [f"{name}: 실행 기록 {len(lines_)}회 — 줄 " + "·".join(map(str, lines_))],
                True,
            )
    for name, ws in sorted(writes.items()):
        origins = sorted({o for o, _ in ws if o > 0})
        vias = {v for _, v in ws}
        if len(origins) < 2 or name in ev.rewrite_ok:
            continue
        if len(vias) == 1 and "" not in vias:
            continue  # only reruns of one script: reported once as rerun:<script>
        note(
            f"dup:{name}",
            [f"{name}: 같은 이름에 쓰는(>) 기록 {len(origins)}곳 — 줄 " + "·".join(map(str, origins))],
            True,
        )
    if any(sl.startswith(("```", "~~~")) for sl in cmd):
        a.errors.append("commands.txt: 펜스처럼 시작하는 줄이 있다")
    return a


def audit_log(a: Audit) -> str:
    out = ["== 과정 기록"]
    for en in a.entries:
        out.append(f"[{en.key}]" + (" 설명 필요" if en.needs_note else ""))
        out.extend("  " + t for t in en.text)
    out.append("== 규칙 5 감사(명령 조각마다)")
    out.extend(f"wrapped {loc}:{n} {label} {sec}" for loc, n, label, sec in a.wrapped)
    out.extend(
        f"not-wrapped {loc}:{n} {label}" + (" 과제 글 그대로" if v else "")
        for loc, n, label, v in a.unwrapped
    )
    out.append(f"wrapped {len(a.wrapped)}")
    out.append(f"not_wrapped {len(a.unwrapped)}")
    out.extend(f"ERROR {e}" for e in a.errors)
    return "\n".join(out) + "\n"


def rule5_line(a: Audit) -> str:
    secs: dict[str, int] = {}
    for *_, s in a.wrapped:
        secs[s] = secs.get(s, 0) + 1
    by = "·".join(f"{s}초 {secs[s]}곳" for s in sorted(secs, key=int))
    items = []
    for loc, n, label, v in a.unwrapped:
        where = f"{n}번 줄" if loc == "commands.txt" else f"{loc} {n}번 줄"
        items.append(f"{where} {label}" + ("(과제 글 그대로)" if v else ""))
    tail = ": " + ", ".join(items) if items else ""
    return (
        f"- 규칙 5: 도구 감사로 셌다(명령 조각마다, git -C 꼴 포함) — 감싼 명령 {len(a.wrapped)}곳"
        + (f"({by})" if by else "")
        + f", 감싸지 않은 명령 {len(a.unwrapped)}곳{tail} — body-audit.log"
    )


def load_notes(path: Path) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    cur = None
    for line in read_lines(path):
        if line.startswith("@"):
            cur = line[1:].strip()
            if cur in sections:
                raise Refused(f"notes: @{cur}가 두 번 나온다")
            sections[cur] = []
        elif cur is None:
            if line.strip():
                raise Refused("notes: 첫 @ 머리 앞에 글이 있다")
        else:
            sections[cur].append(line)
    unknown = set(sections) - {"요약", "결과", "미확인", "병합", "점검표", "일탈"}
    if unknown:
        raise Refused(f"notes: 모르는 머리 {sorted(unknown)}")
    return {k: [ln for ln in v if ln.strip()] for k, v in sections.items()}


def read_value(e: Path, check: dict) -> tuple[str, str]:
    names = check["f"] if isinstance(check["f"], list) else [check["f"]]
    for name in names:
        if (e / name).is_file():
            text = (e / name).read_text(encoding="utf-8")
            return name, text
    raise Refused("근거 파일 없음: " + " 또는 ".join(names))


def judge(e: Path, check: dict) -> tuple[bool, str]:
    ops = [k for k in check if k in OPS]
    if len(ops) != 1 or set(check) - {"f", "line", *OPS}:
        raise Refused(f"spec 검사 꼴이 틀렸다: {check}")
    op, want = ops[0], check[ops[0]]
    name, text = read_value(e, check)
    lines = text.splitlines()
    if "line" in check:
        k = int(check["line"])
        lines = lines[k - 1 : k]
        name = f"{name} {k}번째 줄"
    got = "\n".join(lines).rstrip("\n")
    if op == "eq":
        return got == str(want).rstrip("\n"), f"{name} {got.replace(chr(10), '·')}"
    if op == "last":
        last = next((ln for ln in reversed(lines) if ln.strip()), "")
        return last == want, f"{name} 끝 줄 {last}"
    if op == "first_prefix":
        first = lines[0] if lines else ""
        return first.startswith(want), f"{name} 첫 줄 {first[: len(want) + 20]}"
    if op == "empty":
        return text == "", f"{name} " + ("빈 파일" if text == "" else f"{len(text.encode())}바이트")
    if op == "exists":
        return True, f"{name} 있음"
    if op == "ge":
        ok = got.strip().isdigit() and int(got.strip()) >= int(want)
        return ok, f"{name} {got}(기준 {want} 이상)"
    n = sum(want in ln for ln in lines)
    return n >= 1, f"{name}에 {want} {n}줄"


def criteria_block(task: str, start: str) -> tuple[list[str], list[str]]:
    lines = task.splitlines()
    idx = [i for i, ln in enumerate(lines) if ln.strip() == start]
    if len(idx) != 1:
        raise Refused(f"task.txt에 {start!r} 줄이 {len(idx)}개다(1이어야 한다)")
    block = []
    for ln in lines[idx[0] :]:
        if block and re.match(r"^- \*\*", ln):
            break
        block.append(ln)
    if any(ln.startswith("~~~") for ln in block):
        raise Refused("완료 기준 글에 ~~~ 줄이 있다")
    ids = [m.group(1) for ln in block if (m := re.match(r"^\s+- \(([a-z])\)", ln))]
    return block, ids


def criteria_lines(e: Path, spec: dict, ids: list[str]) -> tuple[list[str], bool]:
    crits = spec.get("criterion", [])
    if [c.get("id") for c in crits] != ids:
        raise Refused(f"spec criterion id {[c.get('id') for c in crits]} != 완료 기준 글 {ids}")
    over = {o["id"]: o for o in spec.get("override", [])}
    out, unmet = [], False
    for c in crits:
        cid = c["id"]
        if c.get("p"):
            if not (e / "checklist.diff").exists() and not (e / "ph-unfilled.log").exists():
                out.append(P_TODO.format(c=cid))
                continue
            for chk in [
                {"f": "checklist.diff", "eq": "exit=0"},
                {"f": "ph-unfilled.log", "eq": "0"},
                *c["checks"],
            ]:
                ok, txt = judge(e, chk)
                if not ok:
                    raise Refused(f"({cid}) 공통 (P)의 근거가 기대와 다르다: {txt}")
            out.append(P_DONE.format(c=cid))
            continue
        results = [judge(e, chk) for chk in c["checks"]]
        txt = ", ".join(t for _, t in results)
        if cid in over:
            o = over[cid]
            if o.get("verdict") not in ("충족", "미충족") or not o.get("ruling"):
                raise Refused(f"override ({cid})의 verdict는 충족·미충족, ruling은 비지 않아야 한다")
            out.append(f"- ({cid}) {o['verdict']}(영록 판정) — {o['ruling']} — 검사: {txt}")
            continue
        bad = [t for ok, t in results if not ok]
        if bad:
            unmet = True
            out.append(f"- ({cid}) **미충족** — 기대와 다른 것: " + ", ".join(bad))
        else:
            out.append(f"- ({cid}) 충족 — {txt}")
    unknown = set(over) - {c["id"] for c in crits}
    if unknown:
        raise Refused(f"override id {sorted(unknown)}가 완료 기준에 없다")
    return out, unmet


def last_record_is_tool(ev: Evidence) -> bool:
    recs = [ln.strip() for ln in ev.commands if ln.strip() and not ln.lstrip().startswith("#")]
    if not recs:
        return False
    if HASH.match(recs[-1]) and len(recs) > 1:
        m = SH_RUN.search(recs[-2])
        return bool(m) and any(TOOL in ln for ln in ev.scripts.get(m.group(2), []))
    return TOOL in recs[-1]


def lint(e: Path, notes: dict[str, list[str]], a: Audit, allowed: set[str]) -> list[str]:
    errs = []
    needs = {
        k: [en.key for en in a.entries if en.needs_note and en.key.startswith(k + ":")] for k in NEG_KINDS
    }
    for sec in ("점검표", "일탈"):
        for ln in notes.get(sec, []):
            for name in CITED.findall(ln):
                if name not in allowed and not (e / name).exists():
                    errs.append(f"@{sec} 근거 파일 없음 {name}: {ln[:60]}")
            for w in FUTURE:
                if w in ln:
                    errs.append(f"@{sec} 과거형이 아닌 말 '{w}': {ln[:60]}")
            for w in ABSOLUTE:
                if w in ln and not COUNTED.search(ln):
                    errs.append(f"@{sec} '{w}'에 'N개 중 N개' 꼴의 수가 없다: {ln[:60]}")
            if any(t in ln for t in NEGATION):
                for kind, words in NEG_KINDS.items():
                    if needs[kind] and any(w in ln for w in words):
                        errs.append(f"@{sec} 부정문이 과정 기록 {needs[kind]}와 어긋난다: {ln[:60]}")
    return errs


def fence(text_lines: list[str], lang: str) -> list[str]:
    return [f"```{lang}", *text_lines, "```"]


def build(
    e: Path, spec: dict, notes: dict[str, list[str]], a: Audit, ev: Evidence, rules: int
) -> tuple[str, bool]:
    errs: list[str] = []
    out = ["## 요약", "", *notes.get("요약", []), "", "## 바뀐 파일", ""]
    changed = spec.get("changed_files", "branch-files.log")
    _, text = read_value(e, {"f": changed})
    out += [f"- `{p}`" for p in text.splitlines() if p.strip()] + ["", "## 결과", ""]
    out += [*notes.get("결과", [])]
    for r in spec.get("result", []):
        name, body = read_value(e, {"f": r["file"]})
        lines = body.splitlines()
        if any(ln.startswith(("```", "~~~")) for ln in lines):
            errs.append(f"{name}: 펜스처럼 시작하는 줄이 있다")
        out += ["", f"- {name}({len(lines)}줄):", "", *fence(lines, "text")]
    block, ids = criteria_block(ev.task, spec.get("criteria_start", "- **완료 기준**:"))
    crit, unmet = criteria_lines(e, spec, ids)
    out += ["", "## 완료 기준 대조", "", "~~~", *block, "~~~", "", *crit, "", "## 실행한 명령", ""]
    out.append(
        f"도구({TOOL})가 만든 절이다 — commands.txt {len(ev.commands)}줄 전체(도구를 부른 기록 줄까지), "
        f"스크립트 파일 {len(ev.scripts)}개, 과정 기록."
    )
    out.append("")
    big = len(ev.commands) > 200
    out += (["<details>"] if big else []) + fence(ev.commands, "text") + (["</details>"] if big else [])
    for name, lines in ev.scripts.items():
        out += ["", f"- {name}:", "", *fence(lines, "sh")]
    out += ["", f"과정 기록({len(a.entries)}개, 도구가 commands.txt와 스크립트에서 뽑았다):", ""]
    rec = [ln for en in a.entries for ln in (f"[{en.key}]", *en.text)] or ["(없음)"]
    out += fence(rec, "text")
    keyed = {}
    for ln in notes.get("일탈", []):
        m = re.match(r"^([a-z]+:[\w.@+:-]+):\s+(\S.*)$", ln)
        if not m:
            errs.append(f"@일탈 줄 꼴은 '<키>: <설명>': {ln[:60]}")
            continue
        keyed[m.group(1)] = m.group(2)
    need = [en.key for en in a.entries if en.needs_note]
    errs += [f"@일탈에 설명 없음: {k}" for k in need if k not in keyed]
    errs += [f"@일탈의 키가 과정 기록에 없다: {k}" for k in keyed if k not in {en.key for en in a.entries}]
    if keyed:
        out += ["", "과정 기록 설명:", ""] + [f"- {k}: {v}" for k, v in keyed.items()]
    sizes = []
    for name in spec.get("size_list", []):
        _, body = read_value(e, {"f": name})
        sizes.append(f"- {name}: {len(body.splitlines())}줄")
    out += ([""] + sizes if sizes else []) + ["", "## CI", ""]
    cname, ctext = read_value(e, {"f": spec.get("checks_files", ["checks-2.log", "checks.log"])})
    rows = [ln for ln in ctext.splitlines() if ln.strip()]
    passed = sum(1 for ln in rows if ln.split("\t")[1:2] == ["pass"])
    out += [f"{cname} 표 {len(rows)}행, 둘째 칸 pass {passed}행.", "", *fence(rows, "text")]
    out += ["", "## 남은 [미확인]", "", *(notes.get("미확인") or ["없음"])]
    out += ["", "## 병합 시 반영", "", *(notes.get("병합") or ["없음"]), "", "## 제출 전 점검표", ""]
    given: dict[int, str] = {}
    for ln in notes.get("점검표", []):
        m = re.match(r"^규칙 (\d+): (\S.*)$", ln)
        if not m:
            errs.append(f"@점검표 줄 꼴은 '규칙 N: …': {ln[:60]}")
            continue
        n = int(m.group(1))
        if n in (5, 12) or n in given or not 1 <= n <= rules:
            errs.append(f"@점검표 규칙 {n}: 도구가 쓰는 줄이거나 겹치거나 범위 밖이다")
        given[n] = m.group(2)
    ph = e / "ph-unfilled.log"
    r12 = R12_TODO
    if ph.exists():
        if ph.read_text(encoding="utf-8").strip() != "0":
            errs.append("ph-unfilled.log가 0이 아니다")
        r12 = R12_DONE
    for n in range(1, rules + 1):
        if n == 5:
            out.append(rule5_line(a))
        elif n == 12:
            out.append(r12)
        elif n in given:
            out.append(f"- 규칙 {n}: {given[n]}")
        else:
            errs.append(f"@점검표에 규칙 {n} 줄이 없다")
    out.append("")
    allowed = {Path(RULES_GLOB).name, *(Path(p).name for p in text.splitlines() if p.strip())}
    errs += lint(e, notes, a, allowed)
    infence = ""
    for k, ln in enumerate(out, 1):
        if not infence and ln[:3] in ("```", "~~~"):
            infence = ln[:3]
            continue
        if infence and ln == infence:
            infence = ""
            continue
        if infence or ln in ("<details>", "</details>"):
            continue
        s = EMAIL.sub("", ln)
        hits = PLACEHOLDER.findall(s) + [w for w in ("todo", "tbd", "xxx", "placeholder") if w in s.lower()]
        if hits:
            errs.append(f"초안 {k}번째 줄 펜스 밖 자리표시 글자 {hits}: {ln[:60]}")
    if errs:
        raise Refused("\n".join(errs))
    return "\n".join(out), unmet


def count_rules(path: Path | None) -> int:
    if path is None:
        home = os.environ.get("HOME") or str(Path.home())
        found = glob.glob(os.path.join(home, RULES_GLOB))
        if len(found) != 1:
            raise Refused(f"규칙 파일이 {len(found)}개다(1이어야 한다)")
        path = Path(found[0])
    n = sum(1 for ln in read_lines(path) if re.match(r"^[0-9]+\. \*\*", ln))
    if n == 0:
        raise Refused(f"{path}: 규칙 줄이 없다")
    return n


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m golmok_tools.jaehwan_body", description=__doc__.splitlines()[0]
    )
    ap.add_argument("evidence", type=Path)
    ap.add_argument("--audit-only", action="store_true")
    ap.add_argument("--spec", type=Path)
    ap.add_argument("--notes", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--rules", type=Path)
    args = ap.parse_args(argv)
    e = args.evidence
    log = e / "body-audit.log"
    a = None
    try:
        if not e.is_dir():
            raise Refused(f"{e}: 폴더가 아니다")
        spec: dict = {}
        if not args.audit_only:
            sp = args.spec or e / "body-spec.toml"
            if not sp.is_file():
                raise Refused(f"spec 없음: {sp.name}")
            spec = tomllib.loads(sp.read_text(encoding="utf-8"))
            bad = set(spec) - SPEC_KEYS
            if bad:
                raise Refused(f"spec에 모르는 키 {sorted(bad)}")
            for table, keys in TABLE_KEYS.items():
                for row in spec.get(table, []):
                    if set(row) - keys:
                        raise Refused(f"spec {table} 표에 모르는 키 {sorted(set(row) - keys)}")
        task_p = e / "task.txt"
        if not args.audit_only and not task_p.is_file():
            raise Refused("task.txt 없음")
        ev = Evidence(e, spec, task_p.read_text(encoding="utf-8") if task_p.is_file() else "")
        a = audit(ev)
        if a.errors:
            raise Refused("\n".join(a.errors))
        if args.audit_only:
            log.write_text(audit_log(a), encoding="utf-8", newline="\n")
            print(
                f"audit: 과정 기록 {len(a.entries)}개, "
                f"wrapped {len(a.wrapped)}, not_wrapped {len(a.unwrapped)}"
            )
            return 0
        if not last_record_is_tool(ev):
            raise Refused(f"commands.txt의 마지막 기록이 이 도구({TOOL}) 실행이 아니다 — 기록을 먼저 더한다")
        rules = count_rules(args.rules)
        notes = load_notes(args.notes or e / "body-notes.txt")
        text, unmet = build(e, spec, notes, a, ev, rules)
    except (Refused, tomllib.TOMLDecodeError, KeyError, ValueError, UnicodeDecodeError) as exc:
        msg = audit_log(a) if a else ""
        if e.is_dir():
            log.write_text(msg + f"REFUSED {exc}\n", encoding="utf-8", newline="\n")
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    log.write_text(audit_log(a), encoding="utf-8", newline="\n")
    (args.out or e / "pr-body.md").write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"pr-body: 과정 기록 {len(a.entries)}개, 미충족 {'있음' if unmet else '없음'}")
    return 3 if unmet else 0


if __name__ == "__main__":
    raise SystemExit(main())
