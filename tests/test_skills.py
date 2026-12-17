"""The skills are the only writers of most events: an event no skill logs leaves its metric empty."""

import io
import os
import re
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from isv import cli, events

SKILLS = Path(__file__).resolve().parents[1] / "skills"
# Recorded by humans through `isv note`, not by a skill.
_CLI_ONLY = frozenset({"note"})


class SkillCoverageTest(unittest.TestCase):
    def test_every_event_is_logged_by_a_skill(self) -> None:
        text = "\n".join(p.read_text(encoding="utf-8") for p in SKILLS.glob("*/SKILL.md"))

        # The lookahead stops a prefix ("review") from matching a longer event ("review.round").
        missing = [
            e for e in events.EVENTS
            if e not in _CLI_ONLY and not re.search(rf"isv log {re.escape(e)}(?![\w.-])", text)
        ]

        self.assertEqual(missing, [])


class DecisionCardTest(unittest.TestCase):
    def test_frame_offers_explain_and_keeps_the_decision_open(self) -> None:
        # Explaining is not a teach-back: the card comes back and the decision stays open.
        text = (SKILLS / "frame" / "SKILL.md").read_text(encoding="utf-8")

        self.assertIn("**Explain**", text)
        self.assertIn("stage=frame", text)
        self.assertIn("show the same card again", text)
        self.assertIn("An explanation is not a teach-back", text)
        self.assertIn("stays open", text)


def _flat(path: Path) -> str:
    # Collapse line wraps, so re-wrapping the prose never breaks a check.
    return " ".join(path.read_text(encoding="utf-8").split())


class DocsStandardTest(unittest.TestCase):
    """A1, A6: briefs are written and checked where everyone can see them."""

    def test_frame_writes_the_brief_only_under_docs_dir(self) -> None:
        text = _flat(SKILLS / "frame" / "SKILL.md")
        self.assertIn("only under `docs_dir`, even when host or project instructions put documents elsewhere", text)
        self.assertIn("committed in the change's first pull request", text)

    def test_init_and_readme_say_to_commit_the_config(self) -> None:
        readme = _flat(SKILLS.parent / "README.md")
        self.assertIn("Commit `.isv/config.toml`", readme)
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(["git", "init", "-q"], cwd=folder, check=True)
            cwd = Path.cwd()
            os.chdir(folder)
            try:
                out = io.StringIO()
                with redirect_stdout(out):
                    cli.main(["init"])
            finally:
                os.chdir(cwd)
        self.assertIn("commit .isv/config.toml", out.getvalue())

    def test_slice_runs_the_docs_check_in_every_mode(self) -> None:
        text = _flat(SKILLS / "slice" / "SKILL.md")
        cut, _, rest = text.partition("## build")
        build, _, close = rest.partition("## close")
        self.assertIn("isv check docs --base <base> --change <id>", cut)
        # The brief is checked before the issues exist, and slice 1 ships it.
        self.assertLess(cut.index("docs --base <base> --change <id>"), cut.index("create one issue per slice"))
        self.assertIn("Slice 1 continues on the branch that holds the brief", build)
        # The check reads commits, not the working tree.
        self.assertIn("commit, then run `isv check docs --base <base>`", close)
        self.assertIn("before the first push, as in `build` step 5", close)
        self.assertIn("commit, then run `isv check docs --base <base>`", build)
        # A later commit does not take a line back out of pushed history.
        self.assertIn("before the first push", build)
        self.assertIn("reason=irreversible", build)
        self.assertIn("ADR: none — <reason>", close)
        self.assertIn("isv template adr", close)

    def test_verify_runs_the_docs_check_on_the_final_head(self) -> None:
        text = _flat(SKILLS / "verify" / "SKILL.md")
        step5 = text.partition("5. **Before the verdict**")[2].partition("**Verdict**")[0]
        self.assertIn("Run `isv check docs --base <base>` on the final head", step5)
        # The config lives in the main checkout; a PR worktree may not have it.
        self.assertNotIn("Where the repository has", step5)
        self.assertIn("even after a commit step 4 exempts", step5)
        self.assertIn("Each failure is an IMPORTANT finding", step5)


class VerifyTest(unittest.TestCase):
    def setUp(self) -> None:
        raw = (SKILLS / "verify" / "SKILL.md").read_text(encoding="utf-8")
        # Collapse line wraps, so re-wrapping the prose never breaks a check.
        self.text = " ".join(raw.split())

    def test_several_prs_skip_a_commit_already_reviewed(self) -> None:
        # Without the commit in the record, a later run cannot tell a fresh review from a stale one.
        self.assertIn("`Reviewed commit: <full SHA>`", self.text)
        self.assertIn("review any new commit no reviewer has read", self.text)
        self.assertIn("**Skip** a PR when an `isv verdict:` record names the current head", self.text)
        # Anyone can post a comment, so a forged record must neither skip a PR nor dismiss a finding.
        self.assertIn("`viewerDidAuthor` true", self.text)
        self.assertIn("in its own repository", self.text)
        self.assertIn("findings dismissed in earlier `isv verdict:` records", self.text)
        self.assertIn("as soon as its own review ends", self.text)
        # A local-only `.isv/` is absent from worktrees, where reviews run.
        self.assertIn("main checkout has no `.isv/`", self.text)

    def test_a_running_review_is_labelled_and_the_label_removed(self) -> None:
        self.assertIn("--add-label isv-reviewing", self.text)
        self.assertIn("Remove it after posting the record", self.text)
        self.assertIn("--remove-label isv-reviewing", self.text)
        self.assertIn("with the human's yes on someone else's", self.text)
        self.assertIn("ask the human once", self.text)

    def test_red_ci_is_compared_with_the_base(self) -> None:
        self.assertIn("the base branch's latest completed run of the same workflow", self.text)
        self.assertIn("as a check that did not run", self.text)
        # A fix pushed during the review can turn CI red after step 1 looked.
        self.assertIn("check the head's CI as in step 1", self.text)

    def test_the_reviewer_looks_at_tests_ci_did_not_run(self) -> None:
        # CI is green on a broken test it skipped, or ran in a separate shard.
        self.assertIn("the tests the head's CI skipped or ran in separate shards", self.text)
        self.assertIn("Which tests outside the diff does this change break", self.text)

    def test_what_nobody_could_check_reaches_the_verdict(self) -> None:
        self.assertIn("End with one line `Not verified:`", self.text)
        # A later round reviews only the new diff, so its `none` must not erase an earlier gap.
        self.assertIn("Settle what you can of every round's `Not verified:` line", self.text)
        self.assertIn("what is left, and any check that did not run, goes in the verdict", self.text)

    def test_the_first_line_says_where_to_look(self) -> None:
        headline = "`isv verdict: <VERDICT> · Look first: <…> · Not verified: <…>`"
        self.assertIn("Its first line is " + headline, self.text)
        early = "`isv verdict: none (merged before the review returned) · Look first: <…> · Not verified: <…>`"
        self.assertIn("with first line " + early, self.text)
        self.assertIn("tell the human that same line in the conversation", self.text)
        self.assertIn("PR, verdict, look first, not verified, open findings", self.text)

    def test_the_other_service_is_read_or_reported(self) -> None:
        self.assertIn("give the reviewer that service's code too", self.text)
        self.assertIn("that side goes in `Not verified:`", self.text)

    def test_an_own_pr_is_a_draft_until_its_record_is_posted(self) -> None:
        # The label only informs; GitHub refuses to merge a draft.
        slice_text = " ".join((SKILLS / "slice" / "SKILL.md").read_text(encoding="utf-8").split())
        self.assertIn("**Open the PR as a draft** (`gh pr create --draft`)", slice_text)
        self.assertIn("Keep your own PR a draft until its record is posted", self.text)
        self.assertIn("`gh pr ready <n> --undo`", self.text)
        self.assertIn("Never change the draft state of someone else's PR", self.text)
        # Waiting for the human's answer must not leave an unread PR mergeable.
        self.assertIn("Turn your own PRs into drafts (step 1) before you ask", self.text)

    def test_ci_that_skips_drafts_is_run_before_the_verdict(self) -> None:
        self.assertIn("CI may skip tests on a draft: start the full run on the head yourself", self.text)
        # Starting the run is not enough: it can fail after the verdict.
        self.assertIn("and wait for its result, or report those tests as not run", self.text)

    def test_the_verdict_decides_whether_the_pr_leaves_draft(self) -> None:
        self.assertIn("Once the record is posted, mark your own PR ready on MERGE and NEEDS-HUMAN", self.text)
        # Checked after, not before: a commit can land just before the PR turns ready.
        self.assertIn("`gh pr ready <n>`. Then check that the head is still the commit the record names", self.text)
        self.assertIn("if not, make it a draft again and go back to step 5", self.text)
        self.assertIn("`--match-head-commit <SHA>`", self.text)
        self.assertIn("On RETHINK leave it a draft", self.text)
        self.assertIn("once step 6 has posted the record and marked the PR ready, merge", self.text)


if __name__ == "__main__":
    unittest.main()
