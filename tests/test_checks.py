import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from isv import checks, guard
from isv.cli import _template
from isv.config import Config, Detector

GOOD_BODY = """## Why
Charge credits per fill.

## What
Adds the ledger table.

## Verification
pytest -q: 12 passed

## Risk & rollback
Revert the PR; the migration is additive.

## Surface budget
- ledger_entries (table): no existing table records balance movements
"""


class PrBodyTest(unittest.TestCase):
    def test_complete_body_passes(self) -> None:
        self.assertEqual(checks.pr_body(GOOD_BODY, Config(root=Path("."))), [])

    def test_missing_and_empty_sections_fail(self) -> None:
        body = "## Why\nbecause\n\n## What\n\n## Verification\nran it\n"
        problems = checks.pr_body(body, Config(root=Path(".")))
        self.assertIn("empty section: ## What", problems)
        self.assertIn("missing section: ## Risk", problems)
        self.assertIn("missing section: ## Surface budget", problems)


class SurfaceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self._git("init", "-q", "-b", "main")
        self._git("config", "user.email", "t@example.com")
        self._git("config", "user.name", "t")
        (self.repo / "migrations").mkdir()
        (self.repo / "migrations" / "0001.py").write_text("op.create_table('accounts')\n")
        self._git("add", ".")
        self._git("commit", "-q", "-m", "base")
        self._git("checkout", "-q", "-b", "feature")
        (self.repo / "migrations" / "0002.py").write_text(
            "op.create_table('ledger_entries')\nop.create_table(\"quotes\")\n"
        )
        self._git("add", ".")
        self._git("commit", "-q", "-m", "add tables")
        self.config = Config(
            root=self.repo,
            detectors=(
                Detector("table", ("migrations/*.py",), r"create_table\(\s*[\"']([A-Za-z0-9_]+)"),
            ),
            risk_paths=("migrations/**",),
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

    def test_detects_only_added_surface(self) -> None:
        found = checks.detect_surface("main", self.config, self.repo)
        self.assertEqual(sorted(f.identifier for f in found), ["ledger_entries", "quotes"])

    def test_unjustified_surface_fails(self) -> None:
        found = checks.detect_surface("main", self.config, self.repo)
        problems = checks.surface(GOOD_BODY, found)
        self.assertEqual(len(problems), 1)
        self.assertIn("quotes", problems[0])

    def test_none_with_new_surface_fails(self) -> None:
        found = checks.detect_surface("main", self.config, self.repo)
        body = GOOD_BODY.split("## Surface budget")[0] + "## Surface budget\nnone\n"
        self.assertIn("says none", checks.surface(body, found)[0])

    def test_risk_paths(self) -> None:
        self.assertEqual(checks.risk("main", self.config, self.repo), ["migrations/0002.py"])

    def test_glob_double_star_matches_top_level(self) -> None:
        self.assertTrue(checks.matches("test_x.py", ("**/test_*.py",)))
        self.assertTrue(checks.matches("a/b/test_x.py", ("**/test_*.py",)))


# One added line per case: the class it must fail with, and the line.
_VIOLATIONS = (
    ("secret", "key AKIA" + "ABCDEFGHIJKLMNOP here"),
    ("secret", "deploy key-AKIA" + "ABCDEFGHIJKLMNOP here"),
    ("secret", "token-ghp_" + "abcdefghijklmnopqrstuvwxyz0123"),
    ("secret", "key-sk-" + "abcdefghijklmnopqrstuvw0"),
    ("secret", "Use _sk_" + "live_abcdefgh1234_ in tests."),
    ("ipv6", "Old host dead:beef::cafe answered."),
    ("email", "Write to noreplyjohn@corp.test."),
    ("secret-assignment", "password = hunter2"),
    ("secret-assignment", "password = 123456789012"),
    ("secret-assignment", "password: 4a2b"),
    ("secret-assignment", "password: 123"),
    ("secret-assignment", '{"password": "123456789012"}'),
    ("url-credential", "https://AKIA" + "ABCDEFGHIJKLMNOP:pw9yz@host.test/x"),
    ("url-credential", "postgres://app:s3cretpw@db.internal/app"),
    ("url-credential", "redis://:p4ssw0rd@cache.internal:6379/0"),
    ("url-credential", "HTTPS://user:pw9xq@host.test/x"),
    ("account-id", "the account 123456789012 owns it"),
    ("account-id", "The prod account is 123456789012."),
    ("account-id", "bucket cdk-hnb659fds-assets-123456789012-us-east-1"),
    ("account-id", "account:123456789012"),
    ("arn", "role arn:aws:iam::123456789012:role/app"),
    ("arn", "bucket arn:aws:s3:::team-assets"),
    ("arn", "policy arn:aws:iam::aws:policy/ReadOnlyAccess"),
    ("account-id", "role arn:aws:iam::123456789012:role/app in account 210987654321"),
    ("pool-id", "pool ap-southeast-1_AbCdEfGh1"),
    ("pool-id", "identities ap-southeast-1:0b0b0b0b-1c1c-2d2d-3e3e-4f4f4f4f4f4f"),
    ("ipv4", "host 93.184.216.34 on port 8443"),
    ("ipv4", "Reach it at 10.1.2.3."),
    ("ipv6", "host 2a00:1450:4001:81b::200e"),
    ("email", "write to alice@corp.test"),
    ("email", "write to git@corp.test about it"),
    ("email", "write to user+help@product.test"),
    ("email", "write to user'help@product.test"),
    ("local-path", "see /Users/alice/dev/notes.md"),
    ("local-path", "see C:\\Users\\First Last\\work\\notes.md"),
    ("script", "decided by \u8001\u5e08"),
    ("script", "rare \U00020bb7 han"),
    ("script", "jamo \u1100 here"),
    ("script", "kana \u31f0 here"),
    ("script", "kana \U0001b001 here"),
    ("script", "Owner: \u3007\u3007"),
    ("blocked-word", "Mallory approved it"),
    ("blocked-word", "ping @ops-bot today"),
)
# Each must pass: prose, placeholders, documentation values and allowed strings.
_CLEAN = (
    "The token: rotated weekly by the platform.",
    "The secret: stored in the secrets manager.",
    "Bare prefixes such as /Users/ and /home/ are fine, as is /Users/<name>/.",
    "Mail from no-reply@product.test, alice@example.com or bob@example.edu is fine.",
    "Documentation hosts 192.0.2.10 and 2001:db8::1 are fine; so is 12:30:45.",
    "Loopback 127.0.0.1 and ::1 identify no host.",
    "Dashes \u2014 arrows \u2192 and caf\u00e9 are fine.",
    "Support lives at help@product.test.",
    "Clone with git@github.com:org/repo.git and see img/logo@2x.png.",
    "The secret: team/staging/DATABASE_URL, the token: GITHUB_DEPLOY_KEY.",
    "Full-width \uff21 is Latin, not Han, Kana or Hangul.",
    "Quoted 'help@product.test' is the allowed address.",
    "Images live in repository/team-risk-staging-registry-images-eu.",
    "Mask it with `::add-mask::` before export.",
    "Sent from no-reply-staging@product.test.",
    "Read the ::abc:: marker.",
)


class DocsContentTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self._git("init", "-q", "-b", "main")
        self._git("config", "user.email", "t@example.com")
        self._git("config", "user.name", "t")
        (self.repo / "docs" / "designs").mkdir(parents=True)
        # An old violation on a line the branch keeps: not reported.
        (self.repo / "docs" / "designs" / "old.md").write_text("account 999999999999\n")
        self._git("add", ".")
        self._git("commit", "-q", "-m", "base")
        self._git("checkout", "-q", "-b", "feature")
        lines = [line for _, line in _VIOLATIONS] + list(_CLEAN)
        (self.repo / "docs" / "designs" / "new.md").write_text("\n".join(lines) + "\n")
        with (self.repo / "docs" / "designs" / "old.md").open("a") as handle:
            handle.write("clean addition\n")
        # Under an ADR folder, while adr_dir is unset: not scanned.
        (self.repo / "docs" / "decisions").mkdir()
        (self.repo / "docs" / "decisions" / "0001-x.md").write_text("account 123456789012\n")
        self._git("add", ".")
        self._git("commit", "-q", "-m", "docs")
        self.config = Config(
            root=self.repo,
            docs_language="en",
            docs_allow=("help@product.test",),
            docs_blocked_words=("Mallory", "@ops-bot"),
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

    def _problems(self) -> list[str]:
        return checks.docs_content("main", self.config, self.repo)

    def test_each_case_fails_with_its_class(self) -> None:
        problems = self._problems()
        for number, (kind, line) in enumerate(_VIOLATIONS, start=1):
            prefix = f"docs/designs/new.md:{number} {kind}:"
            self.assertTrue(any(p.startswith(prefix) for p in problems), f"{line}: {problems}")

    def test_an_arn_is_reported_once(self) -> None:
        number = [line for _, line in _VIOLATIONS].index("role arn:aws:iam::123456789012:role/app") + 1
        hits = [p for p in self._problems() if p.startswith(f"docs/designs/new.md:{number} ")]
        self.assertEqual(len(hits), 1, hits)

    def test_clean_lines_pass(self) -> None:
        problems = self._problems()
        first_clean = len(_VIOLATIONS) + 1
        for offset, line in enumerate(_CLEAN):
            prefix = f"docs/designs/new.md:{first_clean + offset} "
            self.assertEqual([p for p in problems if p.startswith(prefix)], [], line)

    def test_only_added_lines_in_the_docs_folders(self) -> None:
        problems = self._problems()
        self.assertFalse([p for p in problems if p.startswith("docs/designs/old.md")])
        self.assertFalse([p for p in problems if p.startswith("docs/decisions/")])

    def test_adr_dir_is_scanned_when_set(self) -> None:
        config = Config(root=self.repo, adr_dir="docs/decisions")
        problems = checks.docs_content("main", config, self.repo)
        self.assertIn("docs/decisions/0001-x.md:1 account-id: 123456789012", problems)

    def test_secrets_are_masked(self) -> None:
        joined = "\n".join(self._problems())
        self.assertNotIn("ABCDEFGHIJKLMNOP", joined)
        self.assertNotIn("hunter2", joined)
        self.assertNotIn("s3cretpw", joined)
        self.assertNotIn("p4ssw0rd", joined)
        self.assertNotIn("pw9xq", joined)
        self.assertNotIn("pw9yz", joined)
        numeric = [i for i, (_, line) in enumerate(_VIOLATIONS, 1) if line == "password = 123456789012"][0]
        self.assertNotIn(f"docs/designs/new.md:{numeric} account-id", joined)

    def test_allow_hides_only_the_listed_string(self) -> None:
        path = self.repo / "docs" / "designs" / "new.md"
        path.write_text(path.read_text() + "help@product.test and bob@corp.test\n")
        self._git("commit", "-qam", "more")
        last = len(_VIOLATIONS) + len(_CLEAN) + 1
        hits = [p for p in self._problems() if p.startswith(f"docs/designs/new.md:{last} ")]
        self.assertEqual(len(hits), 1, hits)
        self.assertIn("bob@corp.test", hits[0])

    def test_allow_matches_whole_strings_only(self) -> None:
        path = self.repo / "docs" / "designs" / "new.md"
        path.write_text(path.read_text() + "help@product.test.org and xhelp@product.test\n")
        self._git("commit", "-qam", "more")
        last = len(_VIOLATIONS) + len(_CLEAN) + 1
        hits = [p for p in self._problems() if p.startswith(f"docs/designs/new.md:{last} ")]
        self.assertEqual(len(hits), 2, hits)

    def test_file_names_and_diff_settings_do_not_hide_lines(self) -> None:
        # Non-ASCII and spaced names, a line starting with "++", and a user's diff config.
        folder = self.repo / "docs" / "designs"
        (folder / "\u7b80\u62a5.md").write_text("account 123456789012\n")
        (folder / "my brief.md").write_text("account 123456789012\n")
        (folder / "plus.md").write_text("ok\n++ not a header\naccount 123456789012\n")
        self._git("add", ".")
        self._git("commit", "-q", "-m", "names")
        self._git("config", "diff.noprefix", "true")
        problems = self._problems()
        for name in ("\u7b80\u62a5.md:1", "my brief.md:1", "plus.md:3"):
            self.assertIn(f"docs/designs/{name} account-id: 123456789012", problems)

    def test_renames_and_diff_settings_keep_line_numbers(self) -> None:
        # A renamed file adds nothing; context, big-file and separator settings change nothing.
        folder = self.repo / "docs" / "designs"
        self._git("mv", "docs/designs/old.md", "docs/designs/moved.md")
        text = "".join(f"filler {n}\n" for n in range(30))
        (folder / "spread.md").write_text(text)
        self._git("add", ".")
        self._git("commit", "-q", "-m", "spread")
        lines = text.splitlines()
        lines[2], lines[25] = "account 123456789012", "ok\u2028 account 123456789013"
        (folder / "spread.md").write_text("\n".join(lines) + "\n")
        self._git("commit", "-qam", "edit")
        self._git("config", "diff.interHunkContext", "30")
        self._git("config", "core.bigFileThreshold", "1")
        problems = self._problems()
        self.assertFalse([p for p in problems if p.startswith("docs/designs/moved.md")], problems)
        self.assertIn("docs/designs/spread.md:3 account-id: 123456789012", problems)
        self.assertIn("docs/designs/spread.md:26 account-id: 123456789013", problems)

    def test_a_no_diff_attribute_does_not_hide_a_document(self) -> None:
        (self.repo / ".gitattributes").write_text("*.md -diff\n")
        self._git("add", ".")
        self._git("commit", "-q", "-m", "attributes")
        self.assertIn("docs/designs/new.md:1 secret: AKIA\u2026", self._problems())

    def test_binary_files_and_carriage_returns(self) -> None:
        # A binary asset is skipped, not fatal; a bare CR inside a line hides nothing.
        folder = self.repo / "docs" / "designs"
        # A PNG header whose bytes decode to a Han character.
        (folder / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\n" + "\u6295".encode() + b"\n")
        (folder / "cr.md").write_bytes(b"ok\rnote account 123456789012\n")
        # A copy whose source stays is new content: every line of it is scanned.
        (folder / "copy.md").write_text((folder / "old.md").read_text())
        (folder / "latin.md").write_bytes(b"caf\xe9 account 123456789015\n")
        (folder / "a\rb.md").write_text("fine\n")
        self._git("add", ".")
        self._git("commit", "-q", "-m", "assets")
        problems = self._problems()
        self.assertIn("docs/designs/cr.md:1 account-id: 123456789012", problems)
        self.assertIn("docs/designs/copy.md:1 account-id: 999999999999", problems)
        self.assertIn("docs/designs/latin.md:1 account-id: 123456789015", problems)
        self.assertFalse([p for p in problems if p.startswith("docs/designs/logo.png")], problems)

    def test_cli_reports_and_exits_nonzero(self) -> None:
        (self.repo / ".isv").mkdir()
        (self.repo / ".isv" / "config.toml").write_text('[docs]\nlanguage = "en"\n')
        env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
        run = subprocess.run(
            [sys.executable, "-m", "isv", "check", "docs", "--base", "main"],
            cwd=self.repo, capture_output=True, text=True, env=env,
        )
        self.assertEqual(run.returncode, 1)
        line = [kind for kind, _ in _VIOLATIONS].index("script") + 1
        self.assertIn(f"FAIL docs/designs/new.md:{line} script:", run.stdout)

    def test_language_and_words_are_off_unless_configured(self) -> None:
        problems = checks.docs_content("main", Config(root=self.repo), self.repo)
        self.assertFalse([p for p in problems if " script" in p or " blocked-word" in p])


def _brief(change: str, status: str, outcome: str = "") -> str:
    return f"# T\n\nchange: {change} \u00b7 tier: T2 \u00b7 status: {status}\n\n## Outcome\n{outcome}\n"


def _adr(change: str, extra: int = 0) -> str:
    head = f"# 0001. D\n\n- **Change:** {change}\n- **Brief:** docs/designs/b.md\n- **Status:** accepted\n"
    return head + "".join(f"line {n}\n" for n in range(extra))


class DocsRecordTest(unittest.TestCase):
    """A2-A4: the brief exists, a closed brief records its ADR, an added ADR names its change."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self._git("init", "-q", "-b", "main")
        self._git("config", "user.email", "t@example.com")
        self._git("config", "user.name", "t")
        self.designs = self.repo / "docs" / "designs"
        self.decisions = self.repo / "docs" / "decisions"
        self.designs.mkdir(parents=True)
        self.decisions.mkdir(parents=True)
        # Closed before this branch, with no ADR line: the branch does not change it.
        (self.designs / "2026-11-01-foo.md").write_text(_brief("20261101-foo", "closed"))
        # An ADR from before the standard, without naming lines.
        (self.decisions / "0001-old.md").write_text("# 0001. Old\n\nStatus: accepted\n")
        (self.decisions / "0002-gone.md").write_text("# 0002. Gone\n\nStatus: accepted\nWhy.\nMore.\n")
        self._commit("base")
        self._git("checkout", "-q", "-b", "feature")
        self.config = Config(root=self.repo, adr_dir="docs/decisions")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

    def _commit(self, message: str) -> None:
        self._git("add", "-A")
        self._git("commit", "-q", "-m", message)

    def _records(self, config: Config | None = None) -> list[str]:
        return checks.docs_records("main", config or self.config, self.repo)

    def test_no_brief_until_a_tracked_file_names_the_change(self) -> None:
        missing = checks.docs_brief("20261218-foo", self.config, self.repo)
        self.assertEqual(len(missing), 1)
        self.assertIn("no-brief", missing[0])
        # An older brief with the same slug names another change.
        self.assertEqual(checks.find_briefs("20261218-foo", self.config, self.repo), [])
        # A fenced example of the header line is not a brief.
        (self.designs / "README.md").write_text("# Briefs\n\n  ```\nchange: 20261218-foo \u00b7 tier: T2\n  ```\n")
        self._commit("readme")
        self.assertEqual(checks.find_briefs("20261218-foo", self.config, self.repo), [])

        (self.designs / "2026-12-18-foo.md").write_text(_brief("20261218-foo", "draft"))
        self.assertTrue(checks.docs_brief("20261218-foo", self.config, self.repo), "untracked")
        (self.repo / ".gitignore").write_text("docs/designs/2026-12-18-foo.md\n")
        self._commit("ignore it")
        self.assertTrue(checks.docs_brief("20261218-foo", self.config, self.repo), "ignored")

        (self.repo / ".gitignore").write_text("")
        self._commit("track it")
        self.assertEqual(checks.docs_brief("20261218-foo", self.config, self.repo), [])
        self.assertEqual(checks.find_briefs("20261218-foo", self.config, self.repo), ["docs/designs/2026-12-18-foo.md"])

        # Only committed content counts: the same answer on any machine.
        (self.designs / "staged.md").write_text(_brief("20261218-staged", "draft"))
        self._git("add", "docs/designs/staged.md")
        self.assertTrue(checks.docs_brief("20261218-staged", self.config, self.repo), "staged only")
        (self.designs / "2026-12-18-foo.md").write_text(_brief("20261218-edited", "draft"))
        self.assertTrue(checks.docs_brief("20261218-edited", self.config, self.repo), "working tree only")

    def test_trace_lists_the_same_brief(self) -> None:
        (self.designs / "2026-12-18-foo.md").write_text(_brief("20261218-foo", "draft"))
        self._commit("brief")
        env = {
            **{k: v for k, v in os.environ.items() if k != "ISV_ACTOR"},
            "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
            "ISV_LOG_DIR": str(self.repo / ".isv" / "log"),
        }
        run = subprocess.run(
            [sys.executable, "-m", "isv", "trace", "20261218-foo"],
            cwd=self.repo, capture_output=True, text=True, env=env,
        )
        self.assertIn("brief: docs/designs/2026-12-18-foo.md", run.stdout)
        self.assertNotIn("2026-11-01-foo", run.stdout)

    def test_cli_requires_the_brief_with_change(self) -> None:
        env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
        run = subprocess.run(
            [sys.executable, "-m", "isv", "check", "docs", "--base", "main", "--change", "20261218-foo"],
            cwd=self.repo, capture_output=True, text=True, env=env,
        )
        self.assertEqual(run.returncode, 1)
        self.assertIn("no-brief", run.stdout)

    def test_a_closed_brief_records_its_adr(self) -> None:
        (self.decisions / "0002-other.md").write_text(_adr("20261101-other"))
        (self.decisions / "0003-good.md").write_text(_adr("20261218-adr"))
        (self.decisions / "0007-out.md").write_text("# 7. D\n\n**Change**: 20261218-out\n**Brief**: b.md\n")
        (self.designs / "none-0003.md").write_text(_adr("20261218-adr"))
        (self.decisions / "0003 good.md").write_text(_adr("20261218-adr"))
        (self.decisions / "0003(v2).md").write_text(_adr("20261218-adr"))
        cases = {
            "no-line": ("20261218-noline", "closed", "Shipped."),
            "bare": ("20261218-bare", "closed", "ADR: none"),
            "gone": ("20261218-gone", "closed", "ADR: docs/decisions/0009-gone.md"),
            "other": ("20261218-other", "closed", "ADR: `docs/decisions/0002-other.md`"),
            "reason": ("20261218-reason", "closed", "ADR: none \u2014 reversible; the Decisions table covers it"),
            "adr": ("20261218-adr", "closed", "- ADR: ../decisions/0003-good.md"),
            "draft": ("20261218-draft", "approved", ""),
            "empty": ("20261218-adr", "closed", "ADR: ``"),
            "dated": ("20261218-dated", "Closed (2026-12-20)", "Shipped."),
            "none-file": ("20261218-nf", "closed", "ADR: none-0001.md"),
            "bold": ("20261218-adr", "closed", "- **ADR:** docs/decisions/0003-good.md"),
            "bold-out": ("20261218-out", "closed", "ADR: docs/decisions/0007-out.md"),
            "dashes": ("20261218-dashes", "closed", "ADR: none --"),
            "none-path": ("20261218-adr", "closed", "ADR: none-0003.md"),
            "later-link": ("20261218-adr", "closed", "ADR: missing.md (see ../decisions/0003-good.md)"),
            "spaced": ("20261218-adr", "closed", "ADR: `docs/decisions/0003 good.md`"),
            "tab": ("20261218-tab", "closed", "ADR: `\t`"),
            "leak": ("20261218-leak", "closed", "ADR: https://u:pw9zz@host.test/a.md"),
            "id-leak": ("password=pw8zz1", "closed", "ADR: docs/decisions/0002-other.md"),
            "linked": ("20261218-adr", "closed", "ADR: [0003](../decisions/0003-good.md)"),
            "fenced": ("20261218-fenced", "closed", "```\nADR: none \u2014 example\n```"),
            "nested": ("20261218-nested", "closed", "~~~~\n~~~\nADR: none \u2014 example\n~~~\n~~~~"),
            "mixed": ("20261218-mixed", "closed", "```\n~~~\nADR: none \u2014 example\n```"),
            "trailing": ("20261218-trailing", "closed", "```\n``` not closed\nADR: none \u2014 example\n```"),
            "after": ("20261218-adr", "closed", "````\n```\n````\nADR: docs/decisions/0003-good.md"),
            "parens": ("20261218-adr", "closed", "ADR: docs/decisions/0003(v2).md"),
        }
        for name, args in cases.items():
            (self.designs / f"{name}.md").write_text(_brief(*args))
        self._commit("briefs")

        problems = self._records()
        failing = {name for name in cases if any(p.startswith(f"docs/designs/{name}.md") for p in problems)}
        self.assertEqual(
            failing,
            {"no-line", "bare", "gone", "other", "empty", "dated", "none-file", "dashes", "later-link", "tab", "leak",
             "id-leak", "fenced", "nested", "linked", "mixed", "trailing"},
            problems,
        )
        self.assertNotIn("pw9zz", "\n".join(problems))
        self.assertNotIn("pw8zz1", "\n".join(problems))
        self.assertIn("docs/designs/tab.md:6 adr-record: the ADR line names no file", problems)
        self.assertFalse([p for p in problems if "2026-11-01-foo" in p])
        self.assertTrue(all(" adr-record:" in p for p in problems), problems)

        self.assertEqual(self._records(Config(root=self.repo)), [])

    def test_an_added_adr_names_its_change_and_fits_the_cap(self) -> None:
        (self.decisions / "0004-bare.md").write_text("# 0004. D\n\nNo naming lines.\n")
        (self.decisions / "0005-long.md").write_text(_adr("20261218-long", extra=25))
        (self.decisions / "0006-template.md").write_text(_template("adr"))
        (self.decisions / "0010-late.md").write_text("# 10. D\n\n- **Status:** accepted\n\nContext.\n- **Change:** x\n- **Brief:** y\n")
        # 25 lines, one of them holding U+2028 as content.
        (self.decisions / "0011-sep.md").write_text(_adr("20261218-sep", extra=19) + "a\u2028b\n")
        # 30 lines, the last five blank.
        (self.decisions / "0012-blank.md").write_text(_adr("20261218-blank", extra=20) + "\n" * 5)
        # An added ADR that git would pair with a deleted one as a rename is still added.
        self._git("mv", "docs/decisions/0002-gone.md", "docs/decisions/0009-moved.md")
        with (self.decisions / "0009-moved.md").open("a") as handle:
            handle.write("One more line.\n")
        # Editing an older ADR (marking it superseded) does not require the new lines.
        with (self.decisions / "0001-old.md").open("a") as handle:
            handle.write("Superseded by 0005.\n")
        self._commit("adrs")

        problems = self._records()
        self.assertEqual(
            sorted(p.split(" ", 1)[0] for p in problems),
            ["docs/decisions/0004-bare.md:1", "docs/decisions/0004-bare.md:1",
             "docs/decisions/0009-moved.md:1", "docs/decisions/0009-moved.md:1",
             "docs/decisions/0010-late.md:1", "docs/decisions/0010-late.md:1"],
            problems,
        )
        capped = self._records(Config(root=self.repo, adr_dir="docs/decisions", adr_max_lines=25))
        self.assertEqual([p.split(" ", 1)[0] for p in capped if "0012-blank" in p], ["docs/decisions/0012-blank.md:26"])
        self.assertEqual([p for p in capped if "0005-long" in p], ["docs/decisions/0005-long.md:26 adr-shape: 30 lines, over docs.adr_max_lines = 25"])
        self.assertFalse([p for p in capped if "0006-template" in p or "0011-sep" in p])
        self.assertLessEqual(len(_template("adr").splitlines()), 25)


class GuardTest(unittest.TestCase):
    def test_blocks_force_push_and_no_verify(self) -> None:
        for command in (
            "git push --force origin main",
            "git push -f",
            "git push origin +main",
            "git push --force-with-lease",
            "git commit --no-verify -m x",
        ):
            self.assertIsNotNone(guard.check(command), command)

    def test_allows_ordinary_commands(self) -> None:
        for command in ("git push origin feature", "git commit -m 'fix -f flag'", "ls -f"):
            self.assertIsNone(guard.check(command), command)


class TemplateConfigTest(unittest.TestCase):
    def test_example_detector_parses_when_uncommented(self) -> None:
        # Users enable the example by deleting "# "; it must stay valid TOML.
        text = _template("config")
        block = text[text.index("# [[surface.detectors]]"):]
        raw = tomllib.loads(re.sub(r"(?m)^# ", "", block))
        pattern = raw["surface"]["detectors"][0]["pattern"]
        self.assertEqual(re.search(pattern, 'op.create_table("ledger",').group(1), "ledger")

    def test_project_adr_dir_loads_and_defaults_to_none(self) -> None:
        from isv import config as config_mod
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(config_mod.load(root).adr_dir, "")
            (root / ".isv").mkdir()
            (root / ".isv" / "config.toml").write_text('[project]\nadr_dir = "docs/decisions"\n')
            self.assertEqual(config_mod.load(root).adr_dir, "docs/decisions")

    def test_decision_card_asks_for_the_teachback_answer(self) -> None:
        # A card that only shows its check question lets a bare choice pass for a ruling.
        card = _template("decision-card")
        self.assertIn("**Reply with:**", card)
        self.assertLess(card.index("**Check:**"), card.index("**Reply with:**"))

    def test_decision_card_offers_explain(self) -> None:
        # The card itself names the explain reply, so a tool without buttons still offers it.
        card = _template("decision-card")
        reply = card[card.index("**Reply with:**"):]
        self.assertIn('"explain"', reply)

    def test_example_reviewer_table_parses_when_uncommented(self) -> None:
        text = _template("config")
        block = text[text.index("# [review.external_cmd_by_tool]"):text.index("[risk]")]
        raw = tomllib.loads(re.sub(r"(?m)^# ", "", block))
        self.assertTrue(raw["review"]["external_cmd_by_tool"]["codex"].startswith("claude "))


if __name__ == "__main__":
    unittest.main()
