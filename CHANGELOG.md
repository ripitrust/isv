# Changelog

Flow (METHOD.md, skills) and CLI share one version. Each entry says what changed and the
evidence that motivated it.

## 0.4.0 — 2026-12-17

- Briefs and ADRs are committed and publishable. `frame` writes the brief only under `docs_dir`,
  even when other instructions put documents in a private folder, and it ships with the first slice.
- `isv check docs --base <ref>` scans the lines a branch adds to briefs and ADRs for secret values,
  account IDs and ARNs, identity-pool IDs, IP addresses, email addresses, local machine paths,
  scripts other than `docs.language`, and `docs.blocked_words`; `docs.allow` lets exact strings
  through. With `--change <id>` it also fails until a committed brief names the change; `isv trace`
  finds briefs the same way.
- With `adr_dir` set, a closed brief says `ADR: <path>` or `ADR: none — <reason>`, and each new ADR
  names its change and brief within `docs.adr_max_lines` (0 = no cap). New `isv template adr`.
- `slice` cut, build and close run the check; `verify` runs it on the final head and reports each
  failure as IMPORTANT. `isv init` and the README say to commit `.isv/config.toml`.
- Evidence: across 80 logged design-tier changes in seven pilot repositories, 33 briefs existed only
  in a git-ignored folder and 14 could not be found; of 41 shipped, 25 said nothing about an ADR.
  Tracked briefs and ADRs held account IDs, a public IP address, identity-pool IDs, names and two
  languages. Seven of ten repositories did not commit their config.

## 0.3.2 — 2026-12-14

- slice opens the PR as a draft, and verify keeps the agent's own PR a draft until its review record
  is posted. MERGE and NEEDS-HUMAN then mark it ready; RETHINK leaves it a draft.
- verify starts the tests that CI skips on a draft before the verdict, or reports them as not run.
- Evidence: seven pilot PRs were logged as merged before their review returned, six of them before
  the human asked one agent for drafts and one after. One pilot repository's CI skips the full test
  suite on drafts.

## 0.3.1 — 2026-12-14

- verify's record starts with the verdict, where to look first and what was not verified. The
  conversation and the table for several PRs say the same.
- verify tells the reviewer which tests CI skipped or ran in separate shards, and asks which tests
  outside the diff the change breaks.
- verify gives the reviewer the code of another service the change relies on, when the machine has
  it; otherwise that side is reported as not verified.
- Evidence: 8 merged PRs with a known defect, each reviewed twice. The current prompt found the
  defect in 4 of 16 runs, a 20-question checklist in 8; all 4 extra finds came from the question
  about other tests, on PRs whose CI was green. With it added, the
  prompt found the defect in 6 of 6 runs on those three PRs, up from 0 of 6. The question was
  written after reading the defects, so new PRs must confirm it. For the two defects in another service's code, the reviews said only
  in their last line that they could not check that side. A 0–100 score was tried and dropped: it
  told defective PRs from others less well than PR size did.

## 0.3.0 — 2026-12-12

- verify reviews several PRs in one run: it skips a PR whose record names the current head commit
  (the record now has a `Reviewed commit:` line), gives the reviewer the findings dismissed before,
  and posts each record when its own review ends.
- verify adds an `isv-reviewing` label while a review runs. On someone else's PR it needs the
  human's yes, asked once in a run over several PRs.
- verify compares red CI with the base branch's latest completed run, and reports skipped steps as not run.
- Evidence: in a pilot check of six open PRs, one had already been reviewed at its current commit
  and a dismissed NIT came back; one was merged 58 seconds after its findings were posted; two had
  red CI that matched the base branch only after a manual comparison.

## 0.2.4 — 2026-11-11

- Decision cards offer an **Explain** choice (a button where the tool shows choices, else the
  reply "explain"). It runs `explain` on the decision and shows the same card again; the decision
  stays open, since an explanation is not a teach-back.
- Evidence: in pilot use the human repeatedly typed a request to explain a card before choosing,
  because its buttons offered only the options.

## 0.2.3 — 2026-11-10

- `isv check risk` and `isv check surface` exit 1 with "git not found on PATH" instead of a
  traceback when git is missing, as the config and report code already handled it.
- Evidence: the review of 0.2.2 found the uncaught `FileNotFoundError` in `checks._git`.

## 0.2.2 — 2026-11-10

- `isv check risk` and `isv check surface` exit 1 with git's reason and a `--base` hint when the
  base ref is missing, instead of a traceback. A new local repository has no `origin/main`, the
  default base.
- Evidence: the review of 0.2.1 hit the traceback in a fresh repository.

## 0.2.1 — 2026-11-10

Public release; no flow change.

- MIT licence; README rewritten for someone new to isv (quickstart, daily use, what you'll see,
  every config key, reviewers, team setup, updates); CONTRIBUTING.md.
- isv's own lasting decisions are recorded as ADRs in `docs/decisions` (0001–0004), and its config
  sets `adr_dir`.
- Package and plugin metadata: licence, author, links.
- CHANGELOG evidence names pilot work generically instead of by internal repository.

## 0.2.0 — 2026-11-10

The two-week review (2026-11-02, 2026-11-10) made four flow changes, and the owner added a fifth;
the retro rule allows three (logged as an override). The minor version marks the larger release.

- **Teach-back asked, not assumed:** the decision card ends with "Reply with: your choice and your
  answer to the check". A reply with only a choice is re-asked once; only the human's explicit skip
  closes a decision as *adopted* with `teachback=declined` (plus their override), and a bare choice
  is never logged as one. `isv report` counts skips that have no `declined`.
- **Stopping rules:** another review round runs only for an open IMPORTANT finding or changed
  behaviour code. A round with only nits ends the review; a comment, doc or test-only fix needs no new
  round, logged as `review.skipped`. Fixes that grew the diff are cut before the next round.
- **Checks that can fail:** each acceptance check names one mutation of the code that turns it red. On
  a risk path, slice build makes the mutation, sees the test go red, and records it in the PR body.
- **Attack the Premise:** a second stop, failed fix or RETHINK from the same premise stops for the
  premise itself, stated in one sentence, instead of a third fix.
- **Lasting decisions get an ADR:** at close, a decision that is hard to reverse, surprising and a
  real trade-off gets a one-paragraph ADR in the new `project.adr_dir`; without one, the brief stays
  the record.

Evidence (two weeks, 5 repositories, 88 PRs, 168 review rounds):
- 16 of 33 human decisions closed without a teach-back in week 2. Transcripts show the owner replying
  with a choice because the card never asked for the answer; where agents re-asked (a payments change, six times),
  every second reply was a correct teach-back. One agent logged the owner's picks as the owner's own
  overrides.
- 19 review rounds returned only nits, and 4 were still followed by another round; nits tripled in
  week 2 (171).
- Agents mutated code by hand to prove tests (two pilot changes); a review found a precision test
  that stays green under a float bug (a payments API change).
- The same premise failed repeatedly: a security change stopped 4 times on one staging-window
  assumption; a payout change needed a second review after two falsified premises.
- isv never mentioned ADRs: since 10-26 they appeared only where a repository's own rules asked
  (3 and 8 in two pilot repositories, the 8 from another team's flow), and nothing indexed decisions across
  briefs; three repositories keep their briefs git-ignored.

## 0.1.8 — 2026-10-27

The retro of the first T2 change (C1, a ledger service) made three flow changes:

- **Decisions:** a product or one-way decision closes on a teach-back; if the human declines it,
  the decision is *adopted* and logged as an override. Changing a decision the human made stops
  the line and brings a new card, never agent-decided. What a user pays or receives, and which
  price applies, is a product decision. `isv report` adds teach-back coverage (human decisions
  that had one) beside the first-pass rate, which leaves skips out.
- **Close:** `shipped` means every acceptance check ran and passed, listed with its evidence in the
  Outcome. A check that cannot run blocks the close and becomes a slice under the same brief.
  `change.closed` is logged once the close PR has merged.
- **Versions:** a change runs on the flow version it started under. `isv log change.started`
  records it as `flow`; older versions are tagged `v<version>`. Releases apply to changes started
  after them, and changes started before 0.1.8 finish under 0.1.7.

Defect fixes: `isv review` runs the reviewer in the current checkout instead of the main one, so it
reads the PR's files; slice cut shows the slice list for approval before it creates issues.

Evidence (C1, 2026-10-26/27, from independent reviews of the work and the flow):
- none of the 5 product or one-way decisions had a teach-back; the first-pass rate of 1.0 rested on
  one decision (coverage, as now reported: 0.167);
- a human decision (d4's error code) was changed as agent-decided and approved only by a merge, and
  two money calls began as agent decisions;
- C1 closed as shipped with acceptance check A12 never run. As designed it could not run, and
  making it runnable took three follow-up changes outside frame and a RETHINK;
- five flow releases landed while C1 was open (+26% flow text): old-format records, four records
  edited after merge, and a fidelity review that never ran;
- the reviewer read a stacked branch's files instead of the PR's, and slice cut created issues
  before the list was approved.

## 0.1.7 — 2026-10-27

- `isv review` picks the reviewer by the tool that wrote the change: `[review.external_cmd_by_tool]`
  maps the `<tool>` of `--author agent:<tool>/<model>` (default `ISV_ACTOR`) to a command. A tool
  not listed uses `review.external_cmd`; an empty entry means no external reviewer (exit 3). With
  the table set and no author tool, it says so on stderr. frame step 7 and verify step 2 pass
  `--author`; on someone else's PR, verify names that PR's tool.
- The Claude reviewer examples use `claude -p --strict-mcp-config --tools Read,Grep,Glob`: `--tools`
  limits the built-in tools to read-only ones, where `--allowedTools` only pre-approved them, and
  `--strict-mcp-config` loads no MCP servers.
- README: install from GitHub for the CLI and for the skills as a Claude Code or Codex plugin, and
  the `.claude/settings.json` lines that make Claude Code offer the plugin in a repository.
- This repository's config: Claude reviews what Codex writes.
- Evidence: on 2026-10-27 Codex 0.164.0 loaded the four skills from a repository's
  `.agents/skills/` and as a plugin from this marketplace, and a Codex session started a T2 under
  isv in a pilot repository. Every pilot config named Codex as the one reviewer, so Codex would
  have reviewed Codex. This change's review found that `ISV_ACTOR` names the reviewing session,
  not the author, when verifying someone else's PR.

## 0.1.6 — 2026-10-26

- METHOD, README and CHANGELOG now agree with verify: RETHINK's comment carries the open finding
  and the approach question, not a merge briefing; RETHINK wins when both verdicts apply; records
  go on the agent's own PRs, and on someone else's only when asked.
- verify: a PR merged before its review returned still gets its record, headed
  `isv verdict: none (merged before the review returned)`, and the early merge is logged as an
  override.
- Evidence: the review of 0.1.5, which returned after its merge, found METHOD contradicting the
  skill on RETHINK and silent on the tie-break. Two PRs in a row (#2, #3) were merged before
  their reviews returned.

## 0.1.5 — 2026-10-26

- verify: every verdict is recorded on the PR in one comment headed `isv verdict: <VERDICT>`:
  each finding from each round with its reviewer, how it was handled (fixed in a commit, or
  dismissed and why), and the briefing for NEEDS-HUMAN or the open finding and approach question
  for RETHINK. It replaces 0.1.4's briefing-only comment.
- verify, from the review of 0.1.4: NEEDS-HUMAN and RETHINK share one `needs-human` label (the
  human acts on both; the comment says which), so the documented search finds both; the search is
  scoped (`--author @me`), because unscoped it spans all of GitHub; MERGE removes the label only
  when present; RETHINK wins when both verdicts apply.
- Evidence: the owner looked for the reviews on two PRs and found nothing. The rounds had
  run locally, one of them before its PR existed, and the log keeps only counts. A fresh-context
  review of 0.1.4, which returned after its merge, found the unscoped search and the unfindable
  RETHINK label.

## 0.1.4 — 2026-10-26

- verify: NEEDS-HUMAN and RETHINK are shown on the PR: a `needs-human` or `rethink` label and a
  comment headed `isv verdict: <VERDICT>` with the briefing; MERGE removes a stale verdict label.
  The briefing now also says what merging triggers (a deploy, a migration) and which checks did
  not run.
- METHOD and README: where the human finds PRs waiting on them
  (`gh search prs --state open --label needs-human`).
- Evidence: the pilot's first NEEDS-HUMAN verdict lived only in the session's chat and the local
  log, and the PR showed nothing. The owner had to ask what the verdict meant and what merging
  would do: it triggered a staging deploy and a migration, and one acceptance check had not run.

## 0.1.3 — 2026-10-26

- frame: the brief review is one round with two reviewers in parallel: necessity (cut, question,
  missing checks) and fidelity (contradictions with the brief's sources or itself, missed
  boundary cases). One combined triage; a second look only at new surface.
- `isv review --prompt-file F` runs `review.external_cmd`, a reviewer from another model family,
  with the prompt on stdin; exit code 3 when none is usable, so the skill falls back to a
  subagent. verify uses it for risk-path PRs.
- `necessity.result` takes optional `lens`, `reviewer` and `contradiction` fields (additive);
  `isv report` shows accepted items per lens.
- Evidence: on the first live brief, the necessity pass (10 items) and a review against the
  design doc and sibling code (6 items, 2 important) barely overlapped, and the pilot noted that
  no reviewer from another model family was reachable.

## 0.1.2 — 2026-10-26

- `isv log` accepts `k=v` fields on either side of an option. argparse without CPython
  gh-59317 (3.11, 3.12.0–3.12.6, 3.13.0) stops collecting them at the first option, so
  `isv log <event> --change <id> k=v`, the order every skill uses, failed there; every version
  failed when fields sat on both sides. Python 3.11+ stays supported.
- docs/events.md: the example line matches what `isv log` writes (`schema`, not `v`; sorted
  keys, inside `data` too), a test keeps them in step, and the tier values are listed.
- Evidence: two independent reviews of this change ran the suite on 3.11–3.14, traced the
  argparse fix to 3.12.7 and 3.13.1, and compared the doc with real log lines.

## 0.1.1 — 2026-10-26

- slice: new `close` mode. When the last slice merges, or the change is abandoned (`frame`
  routes there too), it fills the brief's Outcome, sets the brief to `closed` and logs
  `change.closed`. A T1 change now logs `change.started` in `build`, so it is counted.
- report: human decisions per change counts T2 changes only, since T1 changes never reach
  `frame`; 0.1.0 baselines stay comparable.
- slice build and verify: a PR that changes a public API or contract updates its docs in the
  same PR, and the reviewer checks it.
- tests: every schema event must be logged by some skill (`note` excepted).
- Evidence: during the first live `frame` run in a pilot repository, the owner asked where the
  old flow's final summary step had gone. It had no successor: no skill filled the Outcome or
  logged `change.closed`, so `isv report` could never count a closed change, and the old step's
  "update public docs on API change" rule had been dropped.

## 0.1.0 — 2026-10-26

First internal beta.

- Method: tiers T0/T1/T2, decision triage with teach-back, brief with surface budget and
  executable checks, one-pass necessity review, bounded fresh-context code review with
  MERGE / NEEDS-HUMAN / RETHINK verdicts, stop-the-line conditions.
- Skills: frame, slice, verify, explain.
- CLI: hash-chained per-change event log, report, trace, verify-log, PR checks
  (pr-body, surface, risk), templates, push guard hook.
- Motivation: review of an existing four-step flow, where design documents grew instead of
  shrinking under review, approvals were given without understanding, and reviews had no
  round cap. Baseline metrics will come from this beta.
