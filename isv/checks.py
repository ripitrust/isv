"""Mechanical checks a CI job (or an agent) runs on a change.

- ``pr_body``: the PR body has every required section.
- ``surface``: every new table / flag / RPC / dependency (as defined by the project's
  detectors) added since the base is named in the PR body's "Surface budget" section.
- ``risk``: which changed files fall under the project's risk paths.
- ``docs_content``: lines a branch adds to briefs and ADRs hold no secrets, infrastructure
  identifiers, addresses, local paths, other scripts or blocked words.
"""

from __future__ import annotations

import ipaddress
import posixpath
import re
import subprocess
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from isv.config import Config

_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)
_SURFACE_SECTION = "surface budget"
_NONE_MARKERS = frozenset({"none", "n/a", "-", "nothing new"})


@dataclass(frozen=True)
class Finding:
    kind: str
    identifier: str
    path: str


def matches(path: str, globs: tuple[str, ...]) -> bool:
    """Glob match where a leading ``**/`` also matches files at the top level."""
    for glob in globs:
        if fnmatch(path, glob) or (glob.startswith("**/") and fnmatch(path, glob[3:])):
            return True
    return False


def _sections(body: str) -> dict[str, str]:
    """Map lower-cased heading text → the text under it, until the next heading."""
    found: dict[str, str] = {}
    marks = list(_HEADING.finditer(body))
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(body)
        found[mark.group(1).strip().lower()] = body[mark.end():end].strip()
    return found


def _section(sections: dict[str, str], name: str) -> str | None:
    # "Risk & rollback" satisfies a required "Risk".
    wanted = name.lower()
    for heading, text in sections.items():
        if heading.startswith(wanted):
            return text
    return None


def pr_body(body: str, config: Config) -> list[str]:
    """Return one message per missing or empty required section."""
    sections = _sections(body)
    problems = []
    for name in config.pr_sections:
        text = _section(sections, name)
        if text is None:
            problems.append(f"missing section: ## {name}")
        elif not text:
            problems.append(f"empty section: ## {name}")
    return problems


class CheckError(RuntimeError):
    """A check could not run, e.g. its base ref does not exist."""


def _git(args: list[str], cwd: Path) -> str:
    try:
        result = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, check=False
        )
    except FileNotFoundError:
        raise CheckError("git not found on PATH") from None
    if result.returncode != 0:
        # Every caller diffs against a base ref, and a missing one is the usual cause.
        reason = result.stderr.strip().splitlines()[0] if result.stderr.strip() else "failed"
        raise CheckError(f"git {' '.join(args)}: {reason} (check --base)")
    return result.stdout


def changed_files(base: str, cwd: Path) -> list[str]:
    names = _git(["diff", "--name-only", f"{base}...HEAD"], cwd)
    return [line for line in names.splitlines() if line]


def detect_surface(base: str, config: Config, cwd: Path) -> list[Finding]:
    """New surface introduced by added lines since ``base``, per configured detector."""
    files = changed_files(base, cwd)
    findings: list[Finding] = []
    for detector in config.detectors:
        pattern = re.compile(detector.pattern)
        for path in (f for f in files if matches(f, detector.paths)):
            diff = _git(["diff", "--unified=0", f"{base}...HEAD", "--", path], cwd)
            for line in diff.splitlines():
                if not line.startswith("+") or line.startswith("+++"):
                    continue
                for match in pattern.finditer(line[1:]):
                    identifier = match.group(1) if match.groups() else match.group(0)
                    findings.append(Finding(detector.name, identifier.strip(), path))
    # One entry per (kind, identifier), keeping the first path seen.
    unique: dict[tuple[str, str], Finding] = {}
    for finding in findings:
        unique.setdefault((finding.kind, finding.identifier), finding)
    return list(unique.values())


def surface(body: str, findings: list[Finding]) -> list[str]:
    """Each detected item must be named in the Surface budget section, with a reason."""
    text = _section(_sections(body), _SURFACE_SECTION)
    if text is None:
        return ["missing section: ## Surface budget"]

    declared_none = text.strip().lower() in _NONE_MARKERS
    if declared_none and findings:
        listed = ", ".join(f"{f.kind} {f.identifier}" for f in findings)
        return [f"Surface budget says none, but the diff adds: {listed}"]

    return [
        f"{f.kind} '{f.identifier}' ({f.path}) is new but not justified in ## Surface budget"
        for f in findings
        if f.identifier not in text
    ]


def risk(base: str, config: Config, cwd: Path) -> list[str]:
    """Changed files that fall under the project's risk paths."""
    return [path for path in changed_files(base, cwd) if matches(path, config.risk_paths)]


# Content classes for `docs_content`, in report order. Each pattern finds candidates; some are
# then filtered (`_keep`). Secrets are masked in the report.
_SECRET_CLASSES = frozenset({"secret", "secret-assignment", "url-credential"})
# A match of these is blanked before later classes run: a secret is not echoed by another class,
# and an ARN is not reported again as an account ID.
_BLANKED_CLASSES = _SECRET_CLASSES | {"arn"}
_DOCS_CLASSES: tuple[tuple[str, re.Pattern[str]], ...] = (
    # First, so a key-shaped user name cannot be blanked before its password is found.
    ("url-credential", re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@]*:[^/\s@]+@", re.IGNORECASE)),
    ("secret", re.compile(
        r"(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{8,}|whsec_[A-Za-z0-9]{8,}|(?:AKIA|ASIA)[0-9A-Z]{16}"
        r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
        # Not inside a longer name: "risk-staging-…" holds "sk-staging-…".
        r"|(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    )),
    # A credential name given a value. Prose ("the token: rotated weekly") has no digit in its
    # word, so a value needs a digit or 20+ characters; a path or an UPPER_CASE_NAME names a secret.
    ("secret-assignment", re.compile(
        r"\b(?:password|passwd|secret|token|api[_-]?key)[\"']?\s*[:=]\s*[\"']?"
        r"(?!(?-i:[A-Z][A-Z0-9]*_[A-Z0-9_]*)\b|[^\s\"'<>${}]*/)"
        r"(?=[^\s\"'<>${}]*\d|[^\s\"'<>${}]{20})[^\s\"'<>${}]+",
        re.IGNORECASE,
    )),
    # Any account field: an ID, empty (S3) or "aws" (managed policies).
    ("arn", re.compile(r"\barn:aws[a-z-]*:[a-z0-9-]+:[a-z0-9-]*:[a-z0-9-]*:[^\s`'\")\]]+")),
    ("account-id", re.compile(r"(?<![\w.])\d{12}(?!\w|\.\d)")),
    # User pools (region_ID) and identity pools (region:UUID).
    ("pool-id", re.compile(
        r"\b[a-z]{2}(?:-gov)?-[a-z]+-\d(?:_[A-Za-z0-9]{9}\b"
        r"|:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b)"
    )),
    ("ipv4", re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?!\w|\.\d)")),
    ("ipv6", re.compile(r"(?<![\w:])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?![\w:])")),
    # Not a clone address (git@host:org/repo).
    ("email", re.compile(
        r"\b(?!git@[A-Za-z0-9.-]+:)[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"
    )),
    # A bare prefix, or a placeholder such as <name>, names nobody's machine. Windows user
    # folders may contain spaces.
    ("local-path", re.compile(r"/(?:Users|home)/(?![<{$])[^/\s]+/|[A-Za-z]:\\Users\\(?![<{$])[^\\\n]+?\\")),
)
# Scripts that are not English, for docs.language = "en": Han (radicals, strokes, extensions and
# the Han characters among CJK symbols, such as U+3007),
# Kana (with half-width and supplements) and Hangul (jamo, syllables, half-width).
_NOT_ENGLISH = re.compile(
    "[\u1100-\u11ff\u2e80-\u2fdf\u3005-\u3007\u3021-\u3029\u3038-\u303b\u3040-\u30ff"
    "\u3130-\u318f\u31c0-\u31ff\u3400-\u4dbf\u4e00-\u9fff\ua960-\ua97f\uac00-\ud7ff\uf900-\ufaff\uff65-\uffdc"
    "\U0001b000-\U0001b16f\U00020000-\U0003ffff]"
)
_LANGUAGES = frozenset({"", "en"})
# RFC 5737 / RFC 3849 documentation ranges; loopback and unspecified addresses name no host.
_DOC_NETWORKS = tuple(ipaddress.ip_network(n) for n in (
    "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "2001:db8::/32",
))
_NO_REPLY = re.compile(r"no-?reply(?:[-_.+]|$)", re.IGNORECASE)
_FILE_SUFFIXES = frozenset({"png", "jpg", "jpeg", "gif", "svg", "webp"})  # logo@2x.png
_EXAMPLE_DOMAIN = re.compile(r"(^|\.)example(\.[a-z]+)*$")
_BINARY_PROBE = 8000
_HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
# Fixed diff options, so a user's diff config cannot change what is parsed.
_DIFF = [
    "-c", "core.quotePath=false", "-c", "core.bigFileThreshold=2g",
    "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--unified=0", "--inter-hunk-context=0",
    # A "-diff" attribute must not turn a document into "Binary files differ"; binary assets are
    # skipped by content instead (`_is_binary`).
    "--text",
]


def _keep(kind: str, text: str) -> bool:
    """False for candidates that are documentation values, not real identifiers."""
    if kind in ("ipv4", "ipv6"):
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            return False  # a version string, a time such as 12:30:45
        if text.startswith("::") and not any(c.isdigit() for c in text):
            return False  # "::add-mask::" is a command, not an address
        if address.is_loopback or address.is_unspecified:
            return False
        return not any(address in network for network in _DOC_NETWORKS)
    if kind == "email":
        local, _, domain = text.rpartition("@")
        if _NO_REPLY.match(local):  # no-reply-staging@ too
            return False
        if domain.rsplit(".", 1)[-1].lower() in _FILE_SUFFIXES:
            return False
        return not _EXAMPLE_DOMAIN.search(domain.lower())
    return True


def _git_bytes(args: list[str], cwd: Path) -> bytes:
    try:
        result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=False)
    except FileNotFoundError:
        raise CheckError("git not found on PATH") from None
    if result.returncode != 0:
        reason = result.stderr.decode(errors="replace").strip() or "failed"
        raise CheckError(f"git {' '.join(args)}: {reason.splitlines()[0]} (check --base)")
    return result.stdout


def _git_text(args: list[str], cwd: Path) -> str:
    """``_git`` without newline translation (a bare CR stays inside its line) or decode errors."""
    return _git_bytes(args, cwd).decode("utf-8", errors="replace")


def _is_binary(path: str, cwd: Path) -> bool:
    """Git's own test, on content rather than attributes: a NUL byte in the first 8000 bytes."""
    return b"\0" in _git_bytes(["cat-file", "blob", f"HEAD:{path}"], cwd)[:_BINARY_PROBE]


def _hunk_lines(diff: str) -> list[tuple[int, str]]:
    """(line number, text) of added lines, counted by each hunk's header so content never
    looks like a header (an added line "++ x" shows as "+++ x")."""
    added: list[tuple[int, str]] = []
    old_left = new_left = number = 0
    # Split on newlines only: U+2028 and friends are content.
    for line in diff.split("\n"):
        if old_left or new_left:
            if line.startswith("+"):
                added.append((number, line[1:]))
                number += 1
                new_left -= 1
            elif line.startswith("-"):
                old_left -= 1
            continue
        if hunk := _HUNK.match(line):
            old_left = int(hunk.group(1) or 1)
            number = int(hunk.group(2))
            new_left = int(hunk.group(3) or 1)
    return added


def _added_lines(base: str, folders: list[str], cwd: Path) -> list[tuple[str, int, str]]:
    """(path, line number, text) for every line the branch adds under ``folders``."""
    start = _git(["merge-base", base, "HEAD"], cwd).strip()
    # -z gives each name verbatim; a rename lists its source, then its destination.
    listed = _git_text([*_DIFF, "-z", "--name-status", "-M", "--diff-filter=d", start, "HEAD",
                   "--", *folders], cwd).split("\0")
    added: list[tuple[str, int, str]] = []
    index = 0
    while index < len(listed) - 1:
        status = listed[index]
        renamed = status.startswith("R")
        path = listed[index + 2] if renamed else listed[index + 1]
        index += 3 if renamed else 2
        if _is_binary(path, cwd):
            continue
        if renamed:
            source = listed[index - 2]
            diff = _git_text([*_DIFF, f"{start}:{source}", f"HEAD:{path}"], cwd)
        else:
            diff = _git_text([*_DIFF, start, "HEAD", "--", f":(top,literal){path}"], cwd)
        added += [(path, number, text) for number, text in _hunk_lines(diff)]
    return added


def _shown(kind: str, text: str) -> str:
    return text[:4] + "…" if kind in _SECRET_CLASSES else text


_HEADER_LINES = 10  # a brief's "change: … · status: …" line sits near the top
_ADR_NAMING_LINES = 5
_OUTCOME = re.compile(r"^##\s+Outcome\b")
_NEXT_SECTION = re.compile(r"^#{1,2}\s")
# "none" as a word: "none-0001.md" is a file name. A reason is more than dashes: "none --" has none.
_NONE = re.compile(r"none(?=\s|[\u2014\u2013]|$)", re.IGNORECASE)
_NONE_WITH_REASON = re.compile(r"none(?:\s*[\u2014\u2013]|\s+-+)\s*[^\s\u2014\u2013-]", re.IGNORECASE)
# The ADR reference is a plain path, or `a path` when it holds spaces; links are not parsed.
_QUOTED = re.compile(r"^`([^`]*)`")
# A code fence (CommonMark): it closes on the same character, at least as many, and nothing else.
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def _labelled(name: str) -> re.Pattern[str]:
    # "Name: x", "- Name: x", "- **Name:** x" or "**Name**: x", to fit an existing format.
    return re.compile(rf"^\s*(?:[-*]\s+)?(?:\*\*)?{name}(?::\*\*|\*\*:|:)\s*(.*?)\s*$")


_OUTCOME_ADR = _labelled("ADR")
_ADR_FIELDS = {name: _labelled(name) for name in ("Change", "Brief")}


def _head_file(path: str, cwd: Path) -> str | None:
    """A file's text at HEAD, or None when HEAD has no such file."""
    try:
        return _git_text(["cat-file", "blob", f"HEAD:{path}"], cwd)
    except CheckError:
        return None


def _header(text: str) -> dict[str, str]:
    """Fields of a brief's header line: "change: <id> · tier: T2 · status: closed · …", above any
    code fence or section, so an example of the line in a README is not a header."""
    for line in text.split("\n")[:_HEADER_LINES]:
        if _FENCE.match(line) or line.startswith("## "):
            return {}
        if not line.startswith("change:"):
            continue
        return {key.strip(): value.strip() for key, _, value in (p.partition(":") for p in line.split("\u00b7"))}
    return {}


def _field(text: str, name: str) -> str:
    """The value of an ADR's naming field within its first lines, or ""."""
    for line in text.split("\n")[:_ADR_NAMING_LINES]:
        if (match := _ADR_FIELDS[name].match(line)) and match.group(1):
            return match.group(1)
    return ""


def find_briefs(change: str, config: Config, cwd: Path) -> list[str]:
    """Files under ``docs_dir`` committed at HEAD whose header names ``change``: never by file name,
    as an older change may share the slug, and never from the working tree, so every machine
    gives the same answer."""
    listed = _git_text(["ls-tree", "-r", "-z", "--name-only", "--full-tree", "HEAD", "--",
                        config.docs_dir], cwd).split("\0")
    return [
        path for path in listed
        if path.endswith(".md") and _header(_head_file(path, cwd) or "").get("change") == change
    ]


def docs_brief(change: str, config: Config, cwd: Path) -> list[str]:
    if find_briefs(change, config, cwd):
        return []
    return [f'{config.docs_dir} no-brief: no file committed there has the header "change: {change}"']


def _changed(start: str, folder: str, kinds: str, cwd: Path) -> list[str]:
    """Markdown files under ``folder`` the branch changed, by --diff-filter ``kinds``; a file git
    would pair with a deleted one as a rename still counts as added."""
    listed = _git_text(["diff", "-z", "--name-only", "--no-renames", f"--diff-filter={kinds}", start, "HEAD",
                        "--", f":(top){folder}"], cwd).split("\0")
    return [path for path in listed if path.endswith(".md")]


def _adr_path(value: str) -> str:
    """The path in an Outcome's ADR reference, or "" when it names none."""
    if match := _QUOTED.match(value):
        return match.group(1).strip()
    return value.split()[0] if value.split() else ""


def _adr_text(path: str, brief: str, cwd: Path) -> str | None:
    """The ADR's text at HEAD, read from the repository root or from the brief's folder."""
    for candidate in (path.lstrip("/"), posixpath.normpath(posixpath.join(posixpath.dirname(brief), path))):
        text = _head_file(candidate, cwd)
        if text is not None:
            return text
    return None


def _closes(line: str, fence: str) -> bool:
    # Only the fence's own character, at least as many, and nothing else on the line.
    match = _FENCE.match(line)
    return bool(match) and len(match.group(1)) >= len(fence) and not line.strip().strip(fence[0])


def _record_problems(brief: str, text: str, cwd: Path) -> list[str]:
    """A closed brief's Outcome must say which ADR records the change, or why none does."""
    change = _header(text).get("change", "")
    lines = text.split("\n")
    start = next((n for n, line in enumerate(lines) if _OUTCOME.match(line)), len(lines))
    end = next((n for n in range(start + 1, len(lines)) if _NEXT_SECTION.match(lines[n])), len(lines))
    # An example inside a code block is not the record.
    entries = []
    fence = ""
    for n in range(start + 1, end):
        line = lines[n]
        if fence:
            fence = "" if _closes(line, fence) else fence
            continue
        if opening := _FENCE.match(line):
            fence = opening.group(1)
        elif match := _OUTCOME_ADR.match(line):
            entries.append((n + 1, match.group(1)))
    if not entries:
        return [f'{brief} adr-record: closed brief has no "ADR: <path>" or "ADR: none \u2014 <reason>" line under Outcome']

    # Messages never repeat the line's text: the content scan reports (and masks) what is in it.
    problems = []
    for number, value in entries:
        where = f"{brief}:{number} adr-record:"
        if _NONE.match(value):
            if not _NONE_WITH_REASON.match(value):
                problems.append(f'{where} "ADR: none" needs a reason: "ADR: none \u2014 <reason>"')
            continue
        path = _adr_path(value)
        if not path:
            problems.append(f"{where} the ADR line names no file")
            continue
        adr = _adr_text(path, brief, cwd)
        if adr is None:
            problems.append(f"{where} the ADR it names does not exist at HEAD")
            continue
        if change not in re.split(r"[\s,]+", _field(adr, "Change")):
            problems.append(f'{where} the ADR it names does not name this change on its "Change:" line')
    return problems


def _shape_problems(adr: str, text: str, cap: int) -> list[str]:
    problems = [
        f'{adr}:1 adr-shape: no "{name}:" line in the first {_ADR_NAMING_LINES} lines'
        for name in _ADR_FIELDS if not _field(text, name)
    ]
    # Only "\n" ends a line (U+2028 is content); a final newline does not start another.
    count = len(text.removesuffix("\n").split("\n"))
    if cap and count > cap:
        problems.append(f"{adr}:{cap + 1} adr-shape: {count} lines, over docs.adr_max_lines = {cap}")
    return problems


def docs_records(base: str, config: Config, cwd: Path) -> list[str]:
    """With ``adr_dir`` set: closed briefs the branch changes record their ADR, and ADRs it adds
    name their change and brief and fit ``adr_max_lines``. Without it the Decisions table is the
    record, so nothing is required."""
    if not config.adr_dir:
        return []

    start = _git(["merge-base", base, "HEAD"], cwd).strip()
    problems: list[str] = []
    for brief in _changed(start, config.docs_dir, "d", cwd):
        text = _head_file(brief, cwd) or ""
        if _header(text).get("status", "").lower().startswith("closed"):
            problems += _record_problems(brief, text, cwd)
    for adr in _changed(start, config.adr_dir, "A", cwd):
        problems += _shape_problems(adr, _head_file(adr, cwd) or "", config.adr_max_lines)
    return problems


def docs_content(base: str, config: Config, cwd: Path) -> list[str]:
    """One ``<file>:<line> <class>: <match>`` per violation in lines added under the docs folders."""
    if config.docs_language not in _LANGUAGES:
        raise CheckError(f"docs.language {config.docs_language!r} is not supported (use \"en\")")

    folders = [f":(top){d}" for d in (config.docs_dir, config.adr_dir) if d]
    # Whole strings only: allowing a@x.test must not hide ma@x.test, u+a@x.test or a@x.test.org.
    allows = [re.compile(rf"(?<![\w.@+%-])(?<!\w'){re.escape(a)}(?!\w|[.@-]\w)") for a in config.docs_allow]
    # Bounded by non-word characters, so "@handle" matches; scripts without spaces match anywhere.
    words = [
        re.compile(re.escape(w) if _NOT_ENGLISH.search(w) else rf"(?<!\w){re.escape(w)}(?!\w)", re.IGNORECASE)
        for w in config.docs_blocked_words
    ]
    problems: list[str] = []
    for path, number, text in _added_lines(base, folders, cwd):
        # An allowed string passes where it appears; the rest of the line is still scanned.
        for allowed in allows:
            text = allowed.sub(lambda m: " " * len(m.group(0)), text)
        found: list[tuple[str, str]] = []
        for kind, pattern in _DOCS_CLASSES:
            for match in pattern.finditer(text):
                if _keep(kind, match.group(0)):
                    found.append((kind, match.group(0)))
                if kind in _BLANKED_CLASSES:
                    text = text[:match.start()] + " " * len(match.group(0)) + text[match.end():]
        if config.docs_language == "en":
            found += [("script", m.group(0)) for m in _NOT_ENGLISH.finditer(text)][:1]
        for word in words:
            found += [("blocked-word", m.group(0)) for m in word.finditer(text)]
        problems += [f"{path}:{number} {kind}: {_shown(kind, hit)}" for kind, hit in found]
    return problems
