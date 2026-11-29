"""Mechanical parts of a 재환 PR body, built from the evidence folder (J-37, J-37b; standard library only).

Usage (from tools/):

    python -m golmok_tools.jaehwan_body <E> [--audit-only] [--spec F] [--notes F] [--out F] [--rules F]
                                        [--scripts hash|paste]

<E> is the task's evidence folder. The tool reads E/commands.txt, every E/*-cmd.sh, every E/rec-l<N>.txt,
E/task.txt, the spec (default E/body-spec.toml; with --audit-only it is read when it exists) and the
hand-written notes (default E/body-notes.txt). It writes E/body-audit.log always and, unless --audit-only,
the draft E/pr-body.md (## 요약 up to ## 제출 전 점검표; the placeholder table and the signature stay with
ph.awk). A build run removes the old draft before it starts, so a refusal leaves no draft behind.
--scripts hash (default) lists every *-cmd.sh and rec file as a sha256 line; paste puts script texts in.

Exit codes:
  0  audit written (--audit-only), or draft written with no 미충족 line
  2  refused: no draft; body-audit.log ends with a REFUSED line that says why (any error, never a traceback)
  3  draft written with at least one 미충족 line (computed, or an [[override]] with verdict 미충족)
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
TOOL_RUN = re.compile(r"(?:^|\s)-m\s+golmok_tools\.jaehwan_body(?![\w.])")
RULES_GLOB = ".claude/projects/*golmok/memory/jaehwan-working-rules.md"
DEFAULT_W = "$HOME/projects/golmok-jaehwan"
DEFAULT_ALLOW = ("$TMPDIR/claude", "$HOME/" + RULES_GLOB)
# Files the common subsection reruns under the same name (checks after a body edit).
COMMON_REWRITE = frozenset(
    "rules-path.log rules-path-count.log rule-count.log checklist-lines.log checklist.diff timeout.awk "
    "timeout-count.log timeout-audit.log timeout-audit-cmd.log timeout-audit-rec.log timeout-audit.rc ph.tsv "
    "ph-table.md ph-unfilled.log pr-body.md pr-body-final.md pr-edit.log pr-edit.rc posted-body.md "
    "ph-posted.tsv ph-posted-table.md ph-posted-unfilled.log ph-table.diff signature-last.log home-path.log "
    "body-quotes.txt tsv-quotes.txt quotes-missing.log quotes-check.log body-numbers.txt numbers-check.log "
    "result-prose.txt quotes.rc body-build.log body-build.rc body-audit.log cmd-hashes.log cmd-not-run.log "
    "cmd-hashes.rc rec-hashes.log rec-check.log rec-hashes.rc".split()
)
SPEC_KEYS = frozenset(
    "task w_def e_def allow_paths rewrite_ok changed_files checks_files size_list result criterion "
    "override criteria_start".split()
)
TABLE_KEYS = {"result": {"file"}, "criterion": {"id", "checks", "p"}, "override": {"id", "verdict", "ruling"}}
OPS = ("eq", "last", "first_prefix", "empty", "exists", "ge", "contains")
NET = re.compile(
    r"(?<![\w./$-])(?:[\w.~${}\"-]*/)*"
    r"(git(?:\s+(?:-[Cc]\s+\S+|--[\w-]+(?:=\S+)?))*\s+(?:lfs\s+)?(?:fetch|push|pull|clone|ls-remote)"
    r"|gh\s+[a-z][\w-]*(?:\s+[a-z][\w-]*(?=\s|$))?|pytest|curl|wget|until)(?![\w./-])"
)
TIMEOUT = re.compile(
    r"/usr/bin/timeout(?:\s+(?:-[ks]\s*\S+|--[\w-]+(?:=\S+)?|-[a-z]+))*\s+(\d+(?:\.\d+)?)([smhd]?)(?=\s|$)"
)
UNIT_SECONDS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}
SHC = re.compile(r"(?:^|[\s/])(?:sh|bash|zsh)\s+-[a-zA-Z]*c\s+")
SHC_END = re.compile(r"(?:^|[\s/])(?:sh|bash|zsh)\s+-[a-zA-Z]*c\s*$")
LEAD = re.compile(
    r"(?:(?:then|do|else|elif|if|while|until|time|command|builtin|exec|sudo|nohup)\s+"
    r"|xargs(?:\s+-[nILPsdE]\s*\S+|\s+-\S+)*\s+"
    r"|env(?:\s+-\S+)*(?:\s+[A-Za-z_]\w*=\S*)*\s+"
    r"|[!{]\s+|\(\s*"
    r"|[A-Za-z_]\w*=(?:\"[^\"]*\"|\S*)\s+"
    r"|(?:\S*/)?timeout(?:\s+-[ks]\s*\S+|\s+-\S+)*\s+\d\S*\s+)"
)
RM_HEAD = re.compile(r"^(?:\S*/)?(?:rm|unlink)(?=\s|$)")
RM_ANY = re.compile(r"\s-exec(?:dir)?\s+(?:\S*/)?rm\s|^(?:\S*/)?find\s.*\s-delete(?=\s|$)")
EVAL_HEAD = re.compile(r"^eval(?=\s|$)")
HASH = re.compile(r"^([0-9a-f]{64})(?:\s+(\S+))?$")
HASH_CMD = re.compile(
    r'^\(?(?:cd "\$E" && )?shasum -a 256 "?(?:\$E/)?[\w.@+-]+-cmd\.sh"?\)?(?: >> "\$E/commands\.txt")?$'
)
RUN = re.compile(
    r'(?:^|[;&|(]\s*)(sh|zsh|bash)\s+("?)\$\{?(\w+)\}?("?)/([\w.@+-]+-cmd\.sh)("?)(?=$|[\s;&|)])'
)
REC_NAME = re.compile(r"^rec-l([1-9]\d*)\.txt$")
ASSIGN = re.compile(r'(?:^|[;&]\s*)([A-Za-z_]\w*)="([^"]*)"')
PREFIX = re.compile(r'^(?:\s*[A-Za-z_]\w*="[^"]*";)+\s*')
WRITE = re.compile(r'(?<![>&\d])(?:\d)?>(?![>&])\s*"?\$\{?([A-Za-z_]\w*)\}?"?/([^\s"\';|&<>()]+)')
TEE = re.compile(r'\btee\s+(?!-a)"?\$\{?([A-Za-z_]\w*)\}?"?/([^\s"\';|&<>()]+)')
ROOTS = r"Users|private|var|tmp|Volumes|opt|etc|Applications|Library|usr/local"
PATHS = (
    re.compile(r'"((?:\$HOME|\$\{HOME\}|\$TMPDIR|\$\{TMPDIR\}|~(?=/)|/(?:' + ROOTS + r"))[^\"]*)\"(?!/)"),
    re.compile(r'"\$HOME"(/[^\s"\';|&()<>]*)'),
    re.compile(
        r'(?<![\w$/."-])((?:\$HOME|\$\{HOME\}|\$TMPDIR|\$\{TMPDIR\}|~)/[^\s"\';|&()<>]*'
        r"|/(?:" + ROOTS + r")/[^\s\"';|&()<>]*)"
    ),
)
BARE_ROOTS = frozenset({"$HOME", "${HOME}", "$TMPDIR", "${TMPDIR}", "~"})
VAR_PATH = re.compile(r'\$\{?([A-Za-z_]\w*)\}?"?(/[^\s"\';|&()<>]*)')
REL_UP = re.compile(r'(?<![\w$./-])\.\./[^\s"\';|&()<>]*')
# ASCII file names; a Korean particle right after the name ("fetch.log에") does not hide it.
CITED = re.compile(
    r"(?<![A-Za-z0-9_/.-])([A-Za-z0-9_@+][A-Za-z0-9_.@+-]*\.(?:log|rc|diff|txt|tsv|md|sh|json|csv|awk|ini|toml))"
    r"(?![A-Za-z0-9_/-])"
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
NOTE_SECTIONS = ("요약", "결과", "미확인", "병합", "점검표", "일탈")
NO_FUTURE = frozenset({"병합"})  # 병합 시 반영 says what the merger does next
NO_CITED = frozenset({"미확인", "병합"})  # names files that do not exist yet
# @일탈 line "<key>: <note>"; a key may hold $ ("dup:t4$p-actual.txt") and colons ("nowrap:x-cmd.sh:3").
KEYED = re.compile(r"^([a-z]+:\S+?):\s+(\S.*)$")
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
HASH_NOTE = (
    "스크립트의 내용은 증거 폴더의 같은 이름 파일이고, 그 해시는 위 목록과 commands.txt의 해시 줄이다. "
    "과제 절의 펜스에서 뽑은 스크립트는 task.txt의 그 펜스와 같다."
)
EXPECT = {
    "eq": "{w}",
    "last": "끝 줄 {w}",
    "first_prefix": "첫 줄이 {w}로 시작",
    "empty": "{w}",
    "exists": "있음",
    "ge": "{w} 이상",
    "contains": "{w} 든 줄 1개 이상",
}


class Refused(Exception):
    """The evidence or the inputs disagree; no draft is written."""


@dataclass
class Entry:
    key: str
    text: list[str]
    needs_note: bool
    tokens: tuple[str, ...] = ()


@dataclass
class Audit:
    entries: list[Entry] = field(default_factory=list)
    wrapped: list[tuple[str, int, str, str]] = field(default_factory=list)  # loc, line, label, seconds
    unwrapped: list[tuple[str, int, str, bool]] = field(default_factory=list)  # loc, line, label, verbatim
    scripts: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class Unit:
    raw: str  # the segment as written
    text: str  # the command text that is scanned (literal strings dropped, sh -c script kept)
    outer: str  # inside sh -c: the enclosing segment text before the sh, else ""


def expand(p: str) -> str:
    home = os.environ.get("HOME") or str(Path.home())
    tmp = os.environ.get("TMPDIR") or tempfile.gettempdir()
    p = re.sub(r"^~(?=/|$)", lambda _: home, p)
    p = p.replace("${HOME}", home).replace("$HOME", home).replace("${TMPDIR}", tmp).replace("$TMPDIR", tmp)
    return os.path.normcase(os.path.realpath(p))


def under(p: str, root: str) -> bool:
    return p == root or p.startswith(root.rstrip(os.sep) + os.sep)


def read_text(path: Path) -> str:
    data = path.read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise Refused(f"{path.name}: UTF-8로 읽을 수 없다(바이트 {exc.start})") from exc


def read_lines(path: Path) -> list[str]:
    return read_text(path).splitlines()


def logical(lines: list[str]) -> list[tuple[int, str]]:
    """Join backslash-continued lines; each logical line keeps the number of its first physical line."""
    out: list[tuple[int, str]] = []
    k = 0
    while k < len(lines):
        n, text = k + 1, lines[k]
        while (len(text) - len(text.rstrip("\\"))) % 2 == 1 and k + 1 < len(lines):
            k += 1
            text = text[:-1] + lines[k]
        out.append((n, text))
        k += 1
    return out


def seconds(m: re.Match) -> str:
    return str(round(float(m.group(1)) * UNIT_SECONDS[m.group(2)]))


def segments(line: str) -> list[tuple[str, str]]:
    """Split a shell line at unquoted ; && || | &. Returns (raw text, scan text) per segment.

    The scan text drops single-quoted strings and double-quoted strings without $( (grep patterns,
    printf records) except the script of sh/bash/zsh -c in either quote kind, and stops at an unquoted
    comment.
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
                if not keep:
                    if "$(" not in "".join(scan[dq:]):
                        del scan[dq:]  # a literal string (pgrep/grep pattern), not a command
                    scan.append(c)
            else:
                scan.append(c)
            i += 1
            continue
        if c in "'\"":
            quote, keep = c, bool(SHC_END.search("".join(scan)))
            if c == '"' and not keep:
                scan.append(c)
            dq = len(scan)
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


def units(line: str) -> list[Unit]:
    """Command units: segments, and inside a kept sh -c script its own segments (one level)."""
    out: list[Unit] = []
    for raw, scan in segments(line):
        text = scan.strip()
        m = SHC.search(text)
        if not m or not text[m.end() :].strip():
            out.append(Unit(raw, text, ""))
            continue
        outer = text[: m.start()].strip()
        out.append(Unit(raw, outer, ""))
        out += [Unit(raw, sub.strip(), outer) for _, sub in segments(text[m.end() :])]
    return out


def head(text: str) -> str:
    """The command word of a unit: strip shell keywords, assignments, xargs/env/timeout wrappers."""
    t = text.strip()
    while (m := LEAD.match(t)) and m.end() > 0:
        t = t[m.end() :]
    return t


def net_label(text: str) -> str:
    label = re.sub(r"\s+(?:-[Cc]\s+\S+|--[\w-]+(?:=\S+)?)", "", text)
    return re.sub(r"\s+", " ", label)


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
        self.scripts: dict[str, list[str]] = {}
        for p in sorted(e.glob("*-cmd.sh")):
            if not p.is_file():
                raise Refused(f"{p.name}: 파일이 아니다")
            self.scripts[p.name] = read_lines(p)
        self.recs: dict[str, bytes] = {}
        self.bad_recs: list[str] = []
        for p in sorted(e.glob("rec-l*.txt"), key=lambda q: (len(q.name), q.name)):
            if REC_NAME.match(p.name) and p.is_file():
                read_text(p)
                self.recs[p.name] = p.read_bytes()
            else:
                self.bad_recs.append(p.name)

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

    def allowed(self, p: str, roots: dict[str, str]) -> bool:
        if any(under(p, r) for r in roots.values()):
            return True
        return any(fnmatch.fnmatch(p, a) or under(p, a) for a in self.allow)

    def outside(self, line: str) -> list[str]:
        roots, other = self.aliases(line)
        found = list(other)
        for rx in PATHS:
            for m in rx.finditer(line):
                tok = m.group(1)
                if rx is PATHS[1]:
                    tok = "$HOME" + tok
                if tok.rstrip("/") in BARE_ROOTS:
                    continue  # "$HOME" alone is a search string (home-path check), not a path
                if not self.allowed(expand(tok), roots) and tok not in found:
                    found.append(tok)
        for m in VAR_PATH.finditer(line):
            var, rest = m.groups()
            if var in roots and ".." in rest.split("/"):
                p = os.path.normcase(os.path.normpath(roots[var] + rest))
                tok = f"${var}{rest}"
                if not self.allowed(p, roots) and tok not in found:
                    found.append(tok)
        for m in REL_UP.finditer(line):
            if m.group(0) not in found:
                found.append(m.group(0))
        return found


def block_at(lines: list[str], block: list[str]) -> list[int]:
    if not block:
        return []
    k = len(block)
    return [i + 1 for i in range(len(lines) - k + 1) if lines[i : i + k] == block]


def rec_check(ev: Evidence) -> list[str]:
    """The common-39 ④ check: '<name> not-run' and '<name> no-final-newline', in number order."""
    out = []
    for name, data in ev.recs.items():
        pats = set(data.decode("utf-8").splitlines())
        n = sum(1 for ln in ev.commands if ln in pats)  # grep -c -x -F -f <rec> commands.txt
        if n < data.count(b"\n"):
            out.append(f"{name} not-run")
        if not data.endswith(b"\n"):
            out.append(f"{name} no-final-newline")
    return out


def audit(ev: Evidence) -> Audit:
    a = Audit()
    cmd = ev.commands
    writes: dict[str, list[tuple[int, str]]] = {}
    runs: dict[str, list[int]] = {}
    seen: set[tuple[str, int, int, int]] = set()

    def note(key: str, text: list[str], needs: bool, tokens: tuple[str, ...] = ()) -> None:
        if all(en.key != key for en in a.entries):
            a.entries.append(Entry(key, text, needs, tokens))

    def scan_line(loc: str, n: int, line: str, origin: int, via: str) -> None:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            return
        verb = ev.verbatim(stripped)
        tag = f"{loc}:{n}" if loc != "commands.txt" else str(n)
        for k, u in enumerate(units(stripped)):
            for m in NET.finditer(u.text):
                if (loc, n, k, m.start()) in seen:
                    continue
                seen.add((loc, n, k, m.start()))
                label = net_label(m.group(1))
                t = TIMEOUT.search(u.text[: m.start()]) or TIMEOUT.search(u.outer)
                if t:
                    a.wrapped.append((loc, n, label, seconds(t)))
                    continue
                v = verb or ev.verbatim(u.raw)
                a.unwrapped.append((loc, n, label, v))
                if not v:
                    note(f"nowrap:{tag}", [f"{tag} {label}: /usr/bin/timeout 없음", "  " + u.raw], True)
            h = head(u.text)
            if EVAL_HEAD.match(h):
                note(f"eval:{tag}", [f"{tag} {stripped}"], not verb)
            if RM_HEAD.match(h) or RM_ANY.search(h):
                note(f"rm:{tag}", [f"{tag} {stripped}"], not verb)
        out = ev.outside(stripped)
        if out:
            note(f"out:{tag}", [f"{tag} " + " · ".join(out), "  " + stripped], not verb, tuple(out))
        roots, _ = ev.aliases(stripped)
        for rx in (WRITE, TEE):
            for var, name in rx.findall(stripped):
                if roots.get(var) == ev.e_path or (var not in roots and var == "E"):
                    writes.setdefault(name, []).append((origin, via))

    lines = logical(cmd)
    after_run: set[int] = set()
    for idx, (n, line) in enumerate(lines):
        s = line.strip()
        if s.startswith("#"):
            if re.match(r"^#\s*정정", s):
                m = re.match(r"^#\s*정정\s*:?\s*(\d+)", s)
                if not m:
                    note(f"fix:{n}", [f"{n} {s}", "  대상 줄 번호가 없다"], True)
                    continue
                t = int(m.group(1))
                ok = bool(re.match(r"^# 정정: \d+(?!\d)", s))
                ok = ok and 1 <= t < n and not cmd[t - 1].lstrip().startswith("#")
                body = [f"{n} {s}", f"  대상 {t}: {cmd[t - 1] if 1 <= t <= len(cmd) else '(없는 줄)'}"]
                note(f"fix:{n}", body, not ok)
            else:
                note(f"comment:{n}", [f"{n} {s}", "  # 정정: 말고는 # 줄을 쓰지 않는다(공통 34)"], True)
            continue
        h = HASH.match(s)
        if h:
            if idx not in after_run:
                note(f"hashonly:{n}", [f"{n} 앞 줄이 스크립트 실행 기록이 아닌 해시 줄"], True)
            continue
        if HASH_CMD.match(s):
            continue
        runm = RUN.search(s)
        if runm and ev.aliases(s)[0].get(runm.group(3)) == ev.e_path:
            name = runm.group(5)
            runs.setdefault(name, []).append(n)
            after_run.add(idx + 1)
            if runm.group(1, 2, 4, 6) != ("sh", '"', "", '"'):
                note(f"runfmt:{n}", [f'{n} {s}: 실행 줄 꼴이 sh "$E/{name}"가 아니다'], True)
            nn, nxt = lines[idx + 1] if idx + 1 < len(lines) else (n + 1, "")
            nxt = nxt.strip()
            hm = HASH.match(nxt)
            if name not in ev.scripts:
                note(f"nofile:{n}", [f"{n} {s}: {name}가 지금 없다"], True)
            elif not hm:
                note(f"nohash:{n}", [f"{n} {s}: 다음 줄이 해시 값이 아니다 — {nxt[:80]}"], True)
            else:
                got = hashlib.sha256((ev.e / name).read_bytes()).hexdigest()
                if hm.group(1) != got:
                    a.errors.append(f"commands.txt {nn}: {name} 해시가 지금 파일과 다르다({got[:12]})")
                listed = hm.group(2)
                if listed is None:
                    note(f"hashfmt:{nn}", [f"{nn} 해시 값만 있고 파일 이름이 없다({name})"], False)
                elif listed != name and listed.rsplit("/", 1)[-1] == name:
                    note(f"hashfmt:{nn}", [f"{nn} 해시 줄에 경로가 있다({listed})"], False)
                elif listed != name:
                    a.errors.append(f"commands.txt {nn}: 해시 줄 이름 {listed} != {name}")
            if name in ev.scripts:
                for k, sl in logical(ev.scripts[name]):
                    scan_line(name, k, sl, n, name)
            continue
        scan_line("commands.txt", n, line, n, "")

    for name, slines in ev.scripts.items():
        a.scripts.append(name)
        if name not in runs:
            note(f"norec:{name}", [f"{name}: commands.txt에 실행 기록이 없다"], True)
            for k, sl in logical(slines):
                scan_line(name, k, sl, -1, name)
        if not (slines and slines[0].startswith("# J-")):
            note(f"head:{name}", [f"{name}: 첫 줄이 '# J-'로 시작하지 않는다"], True)
        if any(sl.startswith(("```", "~~~")) for sl in slines):
            a.errors.append(f"{name}: 펜스처럼 시작하는 줄이 있다")

    same: dict[bytes, list[str]] = {}
    for name, data in ev.recs.items():
        same.setdefault(data, []).append(name)
    for name, data in ev.recs.items():
        text = data.decode("utf-8")
        rlines = text.splitlines()
        group = same[data]
        probs = []
        if not data:
            probs.append("빈 파일")
        elif not data.endswith(b"\n"):
            probs.append("끝 줄바꿈 없음")
        if any(ln.lstrip().startswith("#") for ln in rlines):
            probs.append("# 줄이 있다")
        if any(ln.startswith(("```", "~~~")) for ln in rlines):
            a.errors.append(f"{name}: 펜스처럼 시작하는 줄이 있다")
        at = block_at(cmd, rlines)
        if rlines and not at:
            probs.append("내용이 commands.txt에 없다(쓰고 돌리지 않았거나 cat 없이 돌렸다)")
            for k, rl in logical(rlines):
                scan_line(name, k, rl, -1, name)
        elif at and len(at) < len(group) and name == group[-1]:
            probs.append(
                f"같은 내용의 rec 파일 {len(group)}개(" + "·".join(group) + f") 중 {len(at)}번만 있다"
            )
        if len(at) > len(group) and name == group[0]:
            body = [
                f"{name}: 내용이 commands.txt에 {len(at)}번 — 줄 "
                + "·".join(map(str, at))
                + (
                    f"(같은 내용의 rec 파일 {len(group)}개: " + "·".join(group) + ")"
                    if len(group) > 1
                    else ""
                )
            ]
            note(f"rerun:{name}", body, True)
        if probs:
            note(f"rec:{name}", [f"{name}: " + ", ".join(probs)], True)
    nums = {int(REC_NAME.match(name).group(1)) for name in ev.recs}
    for k in range(1, max(nums, default=0) + 1):
        if k not in nums:
            note(f"recgap:{k}", [f"rec-l{k}.txt가 없다(번호의 빈자리)"], True)
    for name in ev.bad_recs:
        note(f"rec:{name}", [f"{name}: 이름이 rec-l<번호>.txt 꼴이 아니다"], True)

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
    a.entries = fold_out(a.entries)
    return a


def fold_out(entries: list[Entry]) -> list[Entry]:
    """One out: entry per set of outside paths: later lines with the same set are listed in the first."""
    first: dict[tuple[tuple[str, ...], bool], Entry] = {}
    kept = []
    for en in entries:
        if en.key.startswith("out:"):
            group = (en.tokens, en.needs_note)
            if group in first:
                first[group].text.append("  같은 경로: " + en.key[4:])
                continue
            first[group] = en
        kept.append(en)
    return kept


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


def is_str_list(v: object, nonempty: bool = False) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v) and (bool(v) or not nonempty)


def check_form(chk: object, where: str) -> None:
    if not isinstance(chk, dict):
        raise Refused(f"{where}: 검사는 {{f = …, <연산> = …}} 표여야 한다")
    ops = [k for k in chk if k in OPS]
    if len(ops) != 1 or set(chk) - {"f", "line", *OPS}:
        raise Refused(f"{where}: 검사 꼴이 틀렸다(연산 하나와 f, 선택 line): {chk}")
    f = chk.get("f")
    if not (isinstance(f, str) or is_str_list(f, nonempty=True)):
        raise Refused(f"{where}: f는 파일 이름이나 비지 않은 이름 목록이어야 한다: {chk}")
    line = chk.get("line", 1)
    if isinstance(line, bool) or not isinstance(line, int) or line < 1:
        raise Refused(f"{where}: line은 1 이상의 정수여야 한다: {chk}")
    op, want = ops[0], chk[ops[0]]
    if op in ("empty", "exists"):
        if want is not True:
            raise Refused(f"{where}: {op}의 값은 true뿐이다: {chk}")
    elif op == "ge":
        if isinstance(want, bool) or not isinstance(want, int) or want < 0:
            raise Refused(f"{where}: ge의 값은 0 이상의 정수여야 한다: {chk}")
    elif isinstance(want, bool) or not isinstance(want, (str, int)):
        raise Refused(f"{where}: {op}의 값은 문자열(또는 정수)이어야 한다: {chk}")
    elif op in ("first_prefix", "contains") and str(want) == "":
        raise Refused(f"{where}: {op}의 값이 비었다: {chk}")


def check_spec(spec: dict) -> None:
    bad = set(spec) - SPEC_KEYS
    if bad:
        raise Refused(f"spec에 모르는 키 {sorted(bad)}")
    for key in ("task", "w_def", "e_def", "changed_files", "criteria_start"):
        if key in spec and not isinstance(spec[key], str):
            raise Refused(f"spec {key}는 문자열이어야 한다")
    for key in ("allow_paths", "rewrite_ok", "size_list"):
        if key in spec and not is_str_list(spec[key]):
            raise Refused(f"spec {key}는 문자열 목록이어야 한다")
    cf = spec.get("checks_files", "checks.log")
    if not (isinstance(cf, str) or is_str_list(cf, nonempty=True)):
        raise Refused("spec checks_files는 파일 이름이나 비지 않은 이름 목록이어야 한다")
    for table, keys in TABLE_KEYS.items():
        rows = spec.get(table, [])
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise Refused(f"spec {table}는 [[{table}]] 표여야 한다")
        for row in rows:
            if set(row) - keys:
                raise Refused(f"spec {table} 표에 모르는 키 {sorted(set(row) - keys)}")
    for r in spec.get("result", []):
        if not isinstance(r.get("file"), str):
            raise Refused("spec result의 file은 파일 이름이어야 한다")
    for c in spec.get("criterion", []):
        cid = c.get("id")
        if not isinstance(cid, str) or not re.fullmatch(r"[a-z]", cid):
            raise Refused(f"spec criterion id는 영문 소문자 한 글자여야 한다: {cid!r}")
        if not isinstance(c.get("p", False), bool):
            raise Refused(f"({cid}) p는 true나 false여야 한다")
        checks = c.get("checks")
        if not isinstance(checks, list) or (not checks and not c.get("p")):
            raise Refused(f"({cid}) checks는 검사 목록이어야 한다(공통 (P) 말고는 하나 이상)")
        for chk in checks:
            check_form(chk, f"({cid})")
    for o in spec.get("override", []):
        if o.get("verdict") not in ("충족", "미충족") or not isinstance(o.get("ruling"), str):
            raise Refused(f"override ({o.get('id')})의 verdict는 충족·미충족, ruling은 비지 않아야 한다")
        if not o["ruling"].strip():
            raise Refused(f"override ({o.get('id')})의 verdict는 충족·미충족, ruling은 비지 않아야 한다")


def load_spec(path: Path, required: bool) -> dict:
    if not path.is_file():
        if required:
            raise Refused(f"spec 없음: {path.name}")
        return {}
    spec = tomllib.loads(read_text(path))
    check_spec(spec)
    return spec


def load_notes(path: Path) -> dict[str, list[tuple[int, str]]]:
    sections: dict[str, list[tuple[int, str]]] = {}
    cur = None
    for n, line in enumerate(read_lines(path), 1):
        if line.startswith("@"):
            cur = line[1:].strip()
            if cur in sections:
                raise Refused(f"{path.name}:{n}: @{cur}가 두 번 나온다")
            sections[cur] = []
        elif cur is None:
            if line.strip():
                raise Refused(f"{path.name}:{n}: 첫 @ 머리 앞에 글이 있다")
        else:
            sections[cur].append((n, line))
    unknown = set(sections) - set(NOTE_SECTIONS)
    if unknown:
        raise Refused(f"notes: 모르는 머리 {sorted(unknown)}")
    return {k: [(n, ln) for n, ln in v if ln.strip()] for k, v in sections.items()}


def texts(notes: dict[str, list[tuple[int, str]]], sec: str) -> list[str]:
    return [ln for _, ln in notes.get(sec, [])]


def read_value(e: Path, check: dict, cid: str = "") -> tuple[str, str]:
    names = check["f"] if isinstance(check["f"], list) else [check["f"]]
    for name in names:
        if (e / name).is_file():
            return name, read_text(e / name)
    raise Refused((f"({cid}) " if cid else "") + "근거 파일 없음: " + " 또는 ".join(names))


def judge(e: Path, check: dict, cid: str = "") -> tuple[bool, str, str]:
    """One spec check: (ok, actual text, expected text)."""
    check_form(check, f"({cid})")
    op = next(k for k in check if k in OPS)
    want = check[op]
    name, text = read_value(e, check, cid)
    lines = text.splitlines()
    sel = text
    if "line" in check:
        k = check["line"]
        if k > len(lines):
            raise Refused(f"({cid}) {name}에 {k}번째 줄이 없다({len(lines)}줄)")
        lines = [lines[k - 1]]
        sel = lines[0]
        name = f"{name} {k}번째 줄"
    got = "\n".join(lines)
    w = str(want)
    if op == "eq":
        w = w.rstrip("\n")
        ok, actual = got == w, f"{name} {got.replace(chr(10), '·')}"
    elif op == "last":
        last = next((ln for ln in reversed(lines) if ln.strip()), "")
        ok, actual = last == w, f"{name} 끝 줄 {last}"
    elif op == "first_prefix":
        first = lines[0] if lines else ""
        ok, actual = first.startswith(w), f"{name} 첫 줄 {first[: len(w) + 20]}"
    elif op == "empty":
        w = "빈 줄" if "line" in check else "빈 파일"
        ok = sel == ""
        actual = f"{name} " + (w if ok else f"{len(sel.encode())}바이트")
    elif op == "exists":
        ok, actual = True, f"{name} 있음"
    elif op == "ge":
        ok = bool(re.fullmatch(r"[0-9]+", got.strip())) and int(got.strip()) >= want
        actual = f"{name} {got.replace(chr(10), '·')}"
    else:
        n = sum(w in ln for ln in lines)
        ok, actual = n >= 1, f"{name}에 {w} {n}줄"
    return ok, actual, EXPECT[op].format(w=w)


def criteria_block(task: str, start: str) -> tuple[list[str], list[str]]:
    lines = task.splitlines()
    idx = [i for i, ln in enumerate(lines) if ln.strip().startswith(start)]
    if len(idx) != 1:
        raise Refused(f"task.txt에 {start!r}로 시작하는 줄이 {len(idx)}개다(1이어야 한다)")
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
    over: dict[str, dict] = {}
    for o in spec.get("override", []):
        if o.get("id") in over:
            raise Refused(f"override ({o.get('id')})가 두 번 나온다")
        over[o.get("id")] = o
    unknown = set(over) - {c["id"] for c in crits}
    if unknown:
        raise Refused(f"override id {sorted(unknown)}가 완료 기준에 없다")
    out, unmet = [], False
    for c in crits:
        cid = c["id"]
        if c.get("p"):
            if cid in over:
                raise Refused(f"override ({cid}): 공통 (P) 기준은 영록 판정으로 바꾸지 않는다")
            if not (e / "checklist.diff").exists() and not (e / "ph-unfilled.log").exists():
                out.append(P_TODO.format(c=cid))
                continue
            for chk in [
                {"f": "checklist.diff", "eq": "exit=0"},
                {"f": "ph-unfilled.log", "eq": "0"},
                *c["checks"],
            ]:
                ok, actual, want = judge(e, chk, cid)
                if not ok:
                    raise Refused(f"({cid}) 공통 (P)의 근거가 기대와 다르다: {actual}(기대 {want})")
            out.append(P_DONE.format(c=cid))
            continue
        results = [judge(e, chk, cid) for chk in c["checks"]]
        shown = [actual if ok else f"{actual}(기대 {want})" for ok, actual, want in results]
        failed = [s for (ok, _, _), s in zip(results, shown, strict=True) if not ok]
        if cid in over:
            o = over[cid]
            state = "미충족" if failed else "충족"
            if o["verdict"] == "미충족":
                unmet = True
                verdict = "**미충족**(영록 판정)"
            else:
                verdict = "충족(영록 판정)"
            out.append(f"- ({cid}) {verdict} — {o['ruling']} — 검사 {state}: " + ", ".join(shown))
            continue
        if failed:
            unmet = True
            out.append(f"- ({cid}) **미충족** — 기대와 다른 것: " + ", ".join(failed))
        else:
            out.append(f"- ({cid}) 충족 — " + ", ".join(shown))
    return out, unmet


def last_record_is_tool(ev: Evidence) -> bool:
    recs = [ln.strip() for ln in ev.commands if ln.strip() and not ln.lstrip().startswith("#")]
    if not recs:
        return False

    def runs_tool(line: str) -> bool:
        return any(TOOL_RUN.search(u.text) for u in units(line))

    if HASH.match(recs[-1]) and len(recs) > 1:
        m = RUN.search(recs[-2])
        return bool(m) and any(runs_tool(ln) for ln in ev.scripts.get(m.group(5), []))
    return runs_tool(recs[-1])


def lint(
    e: Path, notes: dict[str, list[tuple[int, str]]], a: Audit, allowed: set[str], notes_name: str
) -> list[str]:
    errs = []
    kinds = {k: [en.key for en in a.entries if en.key.startswith(k + ":")] for k in NEG_KINDS}
    for sec in NOTE_SECTIONS:
        for n, ln in notes.get(sec, []):
            where = f"{notes_name}:{n} @{sec}"
            if sec == "일탈" and (km := KEYED.match(ln)):
                ln = km.group(2)  # the key names a ledger entry, not a cited file
            if sec not in NO_CITED:
                for name in CITED.findall(ln):
                    if name not in allowed and not (e / name).exists():
                        errs.append(f"{where} 근거 파일 없음 {name}: {ln[:60]}")
            if sec not in NO_FUTURE:
                for w in FUTURE:
                    if w in ln:
                        errs.append(f"{where} 과거형이 아닌 말 '{w}': {ln[:60]}")
            for w in ABSOLUTE:
                if w in ln and not COUNTED.search(ln):
                    errs.append(f"{where} '{w}'에 'N개 중 N개' 꼴의 수가 없다: {ln[:60]}")
            if any(t in ln for t in NEGATION):
                for kind, words in NEG_KINDS.items():
                    if kinds[kind] and any(w in ln for w in words):
                        errs.append(f"{where} 부정문이 과정 기록 {kinds[kind]}와 어긋난다: {ln[:60]}")
    return errs


def fence(text_lines: list[str], lang: str) -> list[str]:
    return [f"```{lang}", *text_lines, "```"]


def sha_lines(e: Path, names: list[str]) -> list[str]:
    return [f"{hashlib.sha256((e / n).read_bytes()).hexdigest()}  {n}" for n in sorted(names)]


def build(
    e: Path,
    spec: dict,
    notes: dict[str, list[tuple[int, str]]],
    a: Audit,
    ev: Evidence,
    rules: int,
    scripts_mode: str = "hash",
    notes_name: str = "body-notes.txt",
) -> tuple[str, bool]:
    errs: list[str] = []
    out = ["## 요약", "", *texts(notes, "요약"), "", "## 바뀐 파일", ""]
    changed = spec.get("changed_files", "branch-files.log")
    _, text = read_value(e, {"f": changed})
    out += [f"- `{p}`" for p in text.splitlines() if p.strip()] + ["", "## 결과", ""]
    out += texts(notes, "결과")
    for r in spec.get("result", []):
        name, body = read_value(e, {"f": r["file"]})
        lines = body.splitlines()
        if any(ln.startswith(("```", "~~~")) for ln in lines):
            errs.append(f"{name}: 펜스처럼 시작하는 줄이 있다")
        out += ["", f"- {name}({len(lines)}줄):", "", *fence(lines, "text")]
    block, ids = criteria_block(ev.task, spec.get("criteria_start", "- **완료 기준**"))
    crit, unmet = criteria_lines(e, spec, ids)
    out += ["", "## 완료 기준 대조", "", "~~~", *block, "~~~", "", *crit, "", "## 실행한 명령", ""]
    out.append(
        f"도구({TOOL})가 만든 절이다 — commands.txt {len(ev.commands)}줄 전체(도구를 부른 기록 줄까지), "
        f"스크립트 파일 {len(ev.scripts)}개, rec 파일 {len(ev.recs)}개, 과정 기록."
    )
    out.append("")
    big = len(ev.commands) > 200
    out += (["<details>"] if big else []) + fence(ev.commands, "text") + (["</details>"] if big else [])
    if scripts_mode == "paste":
        for name, lines in ev.scripts.items():
            out += ["", f"- {name}:", "", *fence(lines, "sh")]
    elif ev.scripts:
        out += ["", *fence(sha_lines(e, list(ev.scripts)), "text"), ""]
        out += [
            f"- 만들었지만 돌리지 않은 스크립트: {en.key[6:]}"
            for en in a.entries
            if en.key.startswith("norec:")
        ]
        out.append(HASH_NOTE)
    if ev.recs:
        out += ["", *fence(sha_lines(e, list(ev.recs)), "text")]
        checks = rec_check(ev)
        if checks:
            out += ["", *(f"- rec 파일 확인: {c}" for c in checks)]
    out += ["", f"과정 기록({len(a.entries)}개, 도구가 commands.txt·스크립트·rec 파일에서 뽑았다):", ""]
    rec = [ln for en in a.entries for ln in (f"[{en.key}]", *en.text)] or ["(없음)"]
    out += fence(rec, "text")
    keyed = {}
    for n, ln in notes.get("일탈", []):
        m = KEYED.match(ln)
        if not m:
            errs.append(f"{notes_name}:{n} @일탈 줄 꼴은 '<키>: <설명>': {ln[:60]}")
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
    out += ["", "## 남은 [미확인]", "", *(texts(notes, "미확인") or ["없음"])]
    out += ["", "## 병합 시 반영", "", *(texts(notes, "병합") or ["없음"]), "", "## 제출 전 점검표", ""]
    given: dict[int, str] = {}
    for k, ln in notes.get("점검표", []):
        m = re.match(r"^규칙 (\d+): (\S.*)$", ln)
        if not m:
            errs.append(f"{notes_name}:{k} @점검표 줄 꼴은 '규칙 N: …': {ln[:60]}")
            continue
        n = int(m.group(1))
        if n in (5, 12) or n in given or not 1 <= n <= rules:
            errs.append(f"{notes_name}:{k} @점검표 규칙 {n}: 도구가 쓰는 줄이거나 겹치거나 범위 밖이다")
        given[n] = m.group(2)
    ph = e / "ph-unfilled.log"
    r12 = R12_TODO
    if ph.exists():
        if read_text(ph).strip() != "0":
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
    errs += lint(e, notes, a, allowed, notes_name)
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
        prog="python -m golmok_tools.jaehwan_body",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("evidence", type=Path)
    ap.add_argument("--audit-only", action="store_true")
    ap.add_argument("--spec", type=Path)
    ap.add_argument("--notes", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--rules", type=Path)
    ap.add_argument("--scripts", choices=("hash", "paste"), default="hash")
    args = ap.parse_args(argv)
    e = args.evidence
    log = e / "body-audit.log"
    draft = args.out or e / "pr-body.md"
    a = None
    try:
        if not e.is_dir():
            raise Refused(f"{e}: 폴더가 아니다")
        if not args.audit_only:
            draft.unlink(missing_ok=True)
        spec = load_spec(args.spec or e / "body-spec.toml", required=not args.audit_only or bool(args.spec))
        task_p = e / "task.txt"
        if not args.audit_only and not task_p.is_file():
            raise Refused("task.txt 없음")
        ev = Evidence(e, spec, read_text(task_p) if task_p.is_file() else "")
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
        notes_p = args.notes or e / "body-notes.txt"
        notes = load_notes(notes_p)
        text, unmet = build(e, spec, notes, a, ev, rules, args.scripts, notes_p.name)
        log.write_text(audit_log(a), encoding="utf-8", newline="\n")
        draft.write_text(text + "\n", encoding="utf-8", newline="\n")
    except Exception as exc:
        why = str(exc) if isinstance(exc, Refused) else f"{type(exc).__name__}: {exc}"
        if e.is_dir():
            try:
                log.write_text(
                    (audit_log(a) if a else "") + f"REFUSED {why}\n", encoding="utf-8", newline="\n"
                )
            except OSError:
                pass
        print(f"REFUSED: {why}", file=sys.stderr)
        return 2
    chars = len(text) + 1
    print(f"pr-body: 과정 기록 {len(a.entries)}개, 미충족 {'있음' if unmet else '없음'}, 글자 {chars}")
    return 3 if unmet else 0


if __name__ == "__main__":
    raise SystemExit(main())
