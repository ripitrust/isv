---
name: verify
description: Independently review one pull request with a fresh-context reviewer — evidence-bound findings on two axes (does it meet the acceptance checks; is it as simple as it can be), a hard round cap, and a verdict of MERGE, NEEDS-HUMAN or RETHINK. Use at the end of every slice build, or on any pull request, or several at once, on request.
---

# verify — independent, bounded review

Log with `isv log <event> --change <id> …` (see `frame` for setup).

## Steps

1. **Gather:** the diff against the base, the PR body, the linked issue and brief (acceptance checks),
   the check output, `isv check risk --base <base>`, the head SHA, and the findings dismissed in
   earlier `isv verdict:` records on the PR, for the reviewer. Count only records from the
   account you post them with (`viewerDidAuthor` true in `gh pr view <n> --json comments`): anyone
   can post a comment.

   When CI is red, compare its failures with the base branch's latest completed run of the same
   workflow: a failure the base also has is PRE-EXISTING, one only the PR has is a finding. Without
   a base run to compare, say so and call none of them pre-existing. Report any step CI skipped
   after a failure (a typecheck, a build) as a check that did not run.

   Also gather the tests the head's CI skipped or ran in separate shards (a docs-only skip, browser
   tests with no job): green CI says nothing about those. When the change relies on how another
   service behaves, give the reviewer that service's code too, if this machine has it: the path of a
   checkout at the version it will run against. Without it, that side goes in `Not verified:`.

   Keep your own PR a draft until its record is posted, so it cannot be merged unread: GitHub refuses
   to merge a draft. If it is not one, run `gh pr ready <n> --undo`. Never change the draft state of
   someone else's PR.

   On your own PR, or with the human's yes on someone else's, also show that a review is running:

   ```
   gh label create isv-reviewing --color FBCA04 --force
   gh pr edit <n> --add-label isv-reviewing
   ```

   Remove it after posting the record (step 6), or when you stop without one:
   `gh pr edit <n> --remove-label isv-reviewing`.

2. **Review with fresh context.** A reviewer that did not write the code: a subagent with no
   conversation history. When the PR touches a risk path, use a **different model family** instead:
   write the material and prompt to a file and run
   `isv review --prompt-file <file> --author agent:<tool>/<model> > <out>`, naming the tool that wrote
   the change: yours on your own PR; on someone else's, theirs when its commits or body show it,
   else `--author unknown` (the default reviewer, with a notice when the per-tool table is set). It
   picks the reviewer for that tool (exit code 3: none is usable, so use the subagent and
   `isv log note` why). Run it from a checkout of the PR's head, such as a worktree: the reviewer
   reads the files where it runs. Give the reviewer the material above and this prompt:

   > Review this pull request on two axes. SPEC: is every acceptance check met; is anything partial
   > (including the docs of a public API or contract it changes), wrong, or beyond scope?
   > Which tests outside the diff does this change break, above all those CI did not run together?
   > SIMPLICITY: what could be removed, what duplicates an existing mechanism
   > (name it), what need not exist? Every finding needs a file:line or a concrete failing case — no
   > evidence, no finding. Label each IMPORTANT (breaks behaviour, data, money, security or the spec),
   > NIT (at most `review.max_nits`, then just a count), or PRE-EXISTING (not introduced here). Do not
   > ask for new mechanisms, abstractions or configuration beyond what the acceptance checks require.
   > Do not repeat findings already dismissed. Zero findings is a valid answer.
   > End with one line `Not verified:` naming what this material cannot settle, or `none`.

   `isv log review.round pr=<n> round=<r> reviewer=<tool/model> important=<n> nit=<n> pre_existing=<n> removal=<n>`.

3. **Author triage:** answer every finding: fixed, or dismissed as wrong / intentional / not-worth /
   pre-existing, each with a one-line reason. `isv log finding.resolved pr=<n> finding=f<k> response=…`.

4. **Rounds:** at most `review.max_rounds` (default 3). From round 2, review only the new diff plus
   still-open IMPORTANT findings. Run another round only when an IMPORTANT finding is open or
   behaviour code changed: a round with only nits ends the review once they are fixed or dismissed,
   and a fix that changes only comments, docs or tests needs no new round
   (`isv log review.skipped pr=<n> round=<r> reason=…`). If the fixes grew the diff, cut before the
   next round. Reaching the cap is not approval. If a still-open IMPORTANT finding traces back to the
   premise an earlier fix already relied on, stop for the premise before another fix (slice's "Same
   premise twice").

5. **Before the verdict**, look at the PR's head again: review any new commit no reviewer has read,
   unless it is a fix step 4 exempts. Then check the head's CI as in step 1, even when you already
   checked an earlier commit. CI may skip tests on a draft: start the full run on the head yourself
   (`gh workflow run <workflow> --ref <branch>`) and wait for its result, or report those tests as
   not run.
   Settle what you can of every round's `Not verified:` line (run the test, read the other service);
   what is left, and any check that did not run, goes in the verdict.
   Where the repository has `.isv/config.toml`, run `isv check docs --base <base>` on the final head,
   even after a commit step 4 exempts from review. Each failure is an IMPORTANT finding.

   **Verdict** — `isv log verdict pr=<n> verdict=… rounds=<r>` (if both NEEDS-HUMAN and RETHINK apply,
   RETHINK):
   - **MERGE**: no open IMPORTANT finding and no risk path touched → once step 6 has posted the
     record and marked the PR ready, merge per the repository's rules,
     with `--match-head-commit <SHA>` so a later commit is not merged unread.
   - **NEEDS-HUMAN**: a risk path is touched → write a briefing of at most 15 lines: what changes for
     users, money, data or security, in plain words; a before/after table; what merging triggers (a
     deploy, a migration); the checks that ran and any that did not; how to roll back. The human
     approves the merge.
   - **RETHINK**: the round cap is reached with an IMPORTANT finding open → stop, and bring the
     approach question to the human, naming the premise the failing fixes share
     (`isv log stop.line reason=cap`).

6. **Record it on the PR**, where the human looks: one comment, posted with
   `gh pr comment <n> --body-file <file>`. Its first line is
   `isv verdict: <VERDICT> · Look first: <…> · Not verified: <…>`, and tell the human that same line
   in the conversation. Look first is the one place most worth the human's time: the open finding,
   else the effect of merging that is hardest to undo, else `nothing`. Name the case, not the file
   type: "a failed run shows as healthy", not "frontend change". Keep each part to one short clause,
   the most important item first, with the rest below. Write `none` when nothing is left unverified.
   Then:
   - `Reviewed commit: <full SHA>`, the head step 5 checked;
   - every finding from every round, one line each: round, reviewer, label, what it says with its
     file:line, and the response (fixed in <commit or PR>, or dismissed and why);
   - for NEEDS-HUMAN, the briefing; for RETHINK, the open finding and the approach question.

   If the PR merged before the review returned, fix what holds in a follow-up PR, then still post
   the record, naming that PR, with first line
   `isv verdict: none (merged before the review returned) · Look first: <…> · Not verified: <…>`, and
   `isv log override step=verify by=human reason=…`.

   Once the record is posted, mark your own PR ready on MERGE and NEEDS-HUMAN: `gh pr ready <n>`. Then
   check that the head is still the commit the record names; if not, make it a draft again and go back
   to step 5. On RETHINK leave it a draft: the approach is still open.

   NEEDS-HUMAN and RETHINK both wait on the human, so both get the same label:

   ```
   gh label create needs-human --color D93F0B --force
   gh pr edit <n> --add-label needs-human
   ```

   On MERGE, remove it if an earlier round added it: check `gh pr view <n> --json labels`, then
   `gh pr edit <n> --remove-label needs-human`. The human lists everything waiting on them with
   `gh search prs --state open --label needs-human --author @me` (when agents open PRs under the
   human's account; otherwise scope it with `--owner <org>`).

On someone else's pull request: run the same review, do not merge, and do not label or comment
unless the human asks.

## Several pull requests at once

1. **List** the open PRs the human means: `gh search prs --state open --owner <org> --limit 200`,
   narrowed to what they asked for.
2. **Skip** a PR when an `isv verdict:` record names the current head commit (`headRefOid` in
   `gh pr view`; which records count: step 1), and report the latest such verdict.
3. **Ask once.** Turn your own PRs into drafts (step 1) before you ask. If any PR left is
   someone else's, ask the human once, before the first review: may you add isv's labels, and may you
   post the record? The answer covers this run.
4. **Verify each one** with the steps above, each with its own reviewer, in parallel where you can.
   Run every command from a checkout of that PR's head, in its own repository. Post each record as
   soon as its own review ends. Log under the PR's change id when it has one, else without
   `--change`; skip logging only where the repository's main checkout has no `.isv/` (a worktree
   may lack it).
5. **Finish with one table:** PR, verdict, look first, not verified, open findings, and who acts
   next. Give the merge order when one PR needs another first, such as the one that fixes the CI the
   others fail on.
