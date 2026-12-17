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


# Content classes for `docs_content`, in report order. Each pattern finds candidates; a few are
# then filtered (`_keep`). Secrets are masked in the report.
_SECRET_CLASSES = frozenset({"secret", "secret-assignment", "url-credential"})
_DOCS_CLASSES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("secret", re.compile(
        r"(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{8,}|whsec_[A-Za-z0-9]{8,}|(?:AKIA|ASIA)[0-9A-Z]{16}"
        r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
        r"|sk-[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    )),
    # A credential name given a value. Prose ("the token: rotated weekly") has no digit in a short
    # word, so a value needs a digit or 20+ characters.
    ("secret-assignment", re.compile(
        r"\b(?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*[\"']?"
        r"(?!(?-i:[A-Z0-9_]+)\b|[^\s\"'<>${}]*/)"
        r"(?=[^\s\"'<>${}]*\d|[^\s\"'<>${}]{20})[^\s\"'<>${}]{6,}",
        re.IGNORECASE,
    )),
    ("url-credential", re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@]*:[^/\s@]+@")),
    ("arn", re.compile(r"\barn:aws[a-z-]*:[a-z0-9-]+:[a-z0-9-]*:\d{12}:")),
    ("account-id", re.compile(r"(?<![\w.:])\d{12}(?!\w|\.\d)")),
    ("pool-id", re.compile(r"\b[a-z]{2}(?:-gov)?-[a-z]+-\d_[A-Za-z0-9]{9}\b")),
    ("ipv4", re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?!\w|\.\d)")),
    ("ipv6", re.compile(r"(?<![\w:])[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?![\w:])")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")),
    # A bare prefix, or a placeholder such as <name>, names nobody's machine.
    ("local-path", re.compile(r"(?:/Users|/home|[A-Za-z]:\\Users)[/\\](?![<{$])[^/\\\s]+[/\\]")),
)
# Scripts that are not English, for docs.language = "en": Han, Kana, Hangul.
_NOT_ENGLISH = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff\uff66-\uff9f]")
_LANGUAGES = frozenset({"", "en"})
# RFC 5737 / RFC 3849 documentation ranges, plus addresses that identify no host.
_DOC_NETWORKS = tuple(ipaddress.ip_network(n) for n in (
    "192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "2001:db8::/32",
))
_NO_REPLY = frozenset({"no-reply", "noreply"})
_NOT_MAILBOX_USERS = frozenset({"git"})  # git@host:org/repo
_FILE_SUFFIXES = frozenset({"png", "jpg", "jpeg", "gif", "svg", "webp"})  # logo@2x.png
_HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _keep(kind: str, text: str) -> bool:
    """False for candidates that are documentation values, not real identifiers."""
    if kind in ("ipv4", "ipv6"):
        try:
            address = ipaddress.ip_address(text)
        except ValueError:
            return False  # a version string, a time such as 12:30:45
        if address.is_loopback or address.is_unspecified:
            return False
        return not any(address in network for network in _DOC_NETWORKS)
    if kind == "email":
        local, _, domain = text.rpartition("@")
        if local.lower() in _NO_REPLY | _NOT_MAILBOX_USERS:
            return False
        if domain.rsplit(".", 1)[-1].lower() in _FILE_SUFFIXES:
            return False
        return not re.search(r"(^|\.)example(\.(com|org|net))?$", domain.lower())
    return True


def _hunk_lines(diff: str) -> list[tuple[int, str]]:
    """(line number, text) of added lines, counted by each hunk's header so content never
    looks like a header (an added line "++ x" shows as "+++ x")."""
    added: list[tuple[int, str]] = []
    old_left = new_left = number = 0
    for line in diff.splitlines():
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
    # -z gives each name verbatim; fixed options keep a user's diff config out of the output.
    listed = _git(["diff", "-z", "--name-only", "--diff-filter=d", f"{base}...HEAD", "--", *folders], cwd)
    added: list[tuple[str, int, str]] = []
    for path in filter(None, listed.split("\0")):
        diff = _git([
            "diff", "--unified=0", "--no-color", "--no-ext-diff", "--no-textconv",
            f"{base}...HEAD", "--", f":(top,literal){path}",
        ], cwd)
        added += [(path, number, text) for number, text in _hunk_lines(diff)]
    return added


def _shown(kind: str, text: str) -> str:
    return text[:4] + "…" if kind in _SECRET_CLASSES else text


def docs_content(base: str, config: Config, cwd: Path) -> list[str]:
    """One ``<file>:<line> <class>: <match>`` per violation in lines added under the docs folders."""
    if config.docs_language not in _LANGUAGES:
        raise CheckError(f"docs.language {config.docs_language!r} is not supported (use \"en\")")

    folders = [f":(top){d}" for d in (config.docs_dir, config.adr_dir) if d]
    # Whole strings only: allowing a@x.test must not hide ma@x.test or a@x.test.org.
    allows = [re.compile(rf"(?<![\w.@-]){re.escape(a)}(?!\w|[.@-]\w)") for a in config.docs_allow]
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
                # A secret is reported once, masked; later classes must not echo it.
                if kind in _SECRET_CLASSES:
                    text = text[:match.start()] + " " * len(match.group(0)) + text[match.end():]
        if config.docs_language == "en":
            found += [("script", m.group(0)) for m in _NOT_ENGLISH.finditer(text)][:1]
        for word in words:
            found += [("blocked-word", m.group(0)) for m in word.finditer(text)]
        # An ARN already reports its account ID.
        if any(kind == "arn" for kind, _ in found):
            found = [f for f in found if f[0] != "account-id"]
        problems += [f"{path}:{number} {kind}: {_shown(kind, hit)}" for kind, hit in found]
    return problems
