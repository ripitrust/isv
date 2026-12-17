# ISV — Intent → Slice → Verify

Version 0.4.0. A development flow for one human working with coding agents. It aims for
code that is correct, small and understood by the person who owns it, with as few human
interruptions as that allows.

```
  intent ──frame──▶ brief ──slice cut──▶ issues ──slice build──▶ PR ──verify──▶ merge
           (T2 only)  ▲ human approves      ▲ human approves        verdict:
                      │ once                │ once                  MERGE / NEEDS-HUMAN / RETHINK
```

## Principles

1. **Size the process to the change.** Most changes need no design document.
2. **The human decides; the agent does the rest.** Humans rule on product rules and
   decisions that are hard to undo. Agents answer factual questions and make reversible choices,
   and record them.
3. **Understanding is a deliverable.** A decision the human cannot explain back has not been made.
4. **Every addition must earn its place.** New tables, flags, services and dependencies are
   declared up front and checked mechanically.
5. **Review is independent and bounded.** Fresh context, evidence for every finding, a hard round cap.
6. **Measure, then change the flow.** Every step leaves a metadata event; retros change at most
   three things.

## Tiers

| Tier | What | Flow |
|---|---|---|
| T0 patch | Bug fix, copy, config value, dependency bump; no new behaviour; under `tiers.t0_max_changed_lines` | change → `verify` |
| T1 slice | New behaviour inside the existing design | `slice build` → `verify` → `slice close` |
| T2 design | New subsystem, data model, public or cross-service contract, money or security rule, irreversible step | `frame` → `slice cut` → `slice build` × n → `verify` × n → `slice close` |

Classify by the change, not by who asks. When unsure, run `frame`: its first step only tiers.

## Human touchpoints

1. Framing: rule on the decisions `frame` surfaces (target: 3–5 per change, one at a time).
2. Approve the brief once.
3. Approve the slice list once.
4. Approve merges whose verdict is NEEDS-HUMAN (changes touching a configured risk path).
5. Release.

Everything else proceeds without asking, unless a stop-the-line condition fires.

## Decisions

| Kind | Who decides | How it is shown |
|---|---|---|
| product / money rule | human | business terms |
| one-way technical door | human | by consequence |
| reversible technical choice | agent | recorded as agent-decided |

Each human decision is a decision card (at most 12 lines) with a check question and an Explain
choice, which explains the card and shows it again without closing it. A decision closes on a
teach-back: the human answers the check question or restates the choice in one sentence, and the
card asks for both in one reply. A reply with only a choice is not enough: the agent asks the check
question once more, and only the human's explicit skip closes the decision as *adopted*, logged as
their override. Outcomes: *ruled* (explained back), *adopted*, *agent-decided*.
What a user pays or receives, and which price applies, is a product decision. A decision the human
made is never changed as agent-decided: the agent stops the line and brings a new card.

## The brief

One file per T2 change, at most `brief.max_lines` lines, written from `isv template brief`.
It opens with at most five plain sentences anyone can read. It holds decisions, a **surface budget**
(every new thing and why an existing one cannot do it) and **executable acceptance checks**, each of
which must fail on a wrong implementation: the brief names one mutation per check.
Before approval, two fresh-context reviewers make one pass in parallel: **necessity** (remove,
question, flag missing checks) and **fidelity** (contradictions with the brief's sources or with
itself, missed boundary cases). Neither may add mechanisms. Fidelity runs on a different model
family when one is configured for the author's tool (`review.external_cmd`, or
`review.external_cmd_by_tool`). There is no second pass unless the revision adds new
surface, and then only for that part. When the last slice merges or the
change is abandoned, `slice close` sets the brief to `closed` and fills its Outcome section, which
replaces a separate summary document. A decision that is hard to reverse, surprising and a real
trade-off also gets a one-paragraph ADR in `project.adr_dir`, so it stays findable after the change
closes; without one, the brief is the record. With `adr_dir` set, the Outcome says `ADR: <path>` for
each ADR or `ADR: none — <reason>`, and each ADR names its change and brief. A change closes as
*shipped* only when every acceptance check has run and passed, with its evidence in the Outcome.

Briefs and ADRs are committed under `docs_dir` and `adr_dir`, never kept only in a private folder,
so every machine and reviewer reads the same record. Each line a branch adds to them must be
publishable, in `docs.language`: no secret values, account IDs or ARNs, identity-pool IDs, IP
addresses (documentation ranges and loopback pass), email addresses (`example.*` and no-reply
senders pass; list a role address in `docs.allow`), local machine paths, or words in
`docs.blocked_words`, such as teammates' names. `isv check docs` enforces this
from `slice cut` to `verify`; lines that already existed are not re-checked.

## Review

A PR that changes a public API or contract updates its docs in the same PR. Risk-path PRs are
reviewed by a different model family when one is configured for the author's tool.
At most `review.max_rounds` rounds. From round 2, the reviewer sees only the new diff and still-open
IMPORTANT findings. Another round runs only for an open IMPORTANT finding or changed behaviour code:
a round with only nits ends the review, and a comment, doc or test-only fix needs no new round.
Each finding needs file:line or a failing case and is IMPORTANT, NIT (capped)
or PRE-EXISTING. Verdicts:

- **MERGE**: nothing IMPORTANT open, no risk path touched.
- **NEEDS-HUMAN**: a risk path is touched. The human gets a briefing of at most 15 lines.
- **RETHINK**: the cap was reached with an IMPORTANT finding still open. The approach goes back
  to the human.

If both NEEDS-HUMAN and RETHINK apply, the verdict is RETHINK.

The agent records every verdict on its own PRs in one comment (on someone else's PR only when
asked): each finding from each round, how it was handled, and the verdict. NEEDS-HUMAN adds the
briefing, RETHINK the open finding and the approach question, and both add a `needs-human` label,
so the human can list everything waiting on them; MERGE leaves no label. A PR merged before its
review returned still gets its record.

The agent's own PR stays a draft until its record is posted, so it cannot be merged unread. MERGE and
NEEDS-HUMAN then mark it ready; RETHINK leaves it a draft. Tests that CI skips on a draft are run
before the verdict or reported as not run.
While a review runs the PR carries an `isv-reviewing` label (on someone else's PR only when the
human agrees); it informs, it does not block a merge.
The record's first line gives the verdict, where the human should look first, and what nobody could
verify, such as another service's side of a contract. The reviewer is told which tests CI skipped or
ran apart, since green CI says nothing about those.
The record names the commit it covers, so a review of several PRs skips those already reviewed at
their current commit. CI failures the base branch also has are PRE-EXISTING.

## Stop the line

The agent stops and asks when:

- an assumption turns out false, or a slice needs a different answer to a decision the human made;
- new surface exceeds the budget;
- the review cap is hit;
- a second stop, failed fix or RETHINK comes from the same premise: the agent states that premise in
  one sentence and proposes removing it, rather than a third fix;
- an acceptance check cannot be executed (it becomes a slice under the same brief, and the change
  cannot close as shipped until it has run);
- the next action is irreversible or outward-facing.

## Comprehension

- `frame` opens with a current-state primer generated from the code.
- Designs must pass the explainability test: five sentences and one diagram. When a design fails,
  the design gets simpler, not the wording.
- The `explain` skill answers "I'm lost" one level at a time, grounded in the code.

## Measurement

`isv log` records metadata events (no code, no prompts, no secrets) to a local, hash-chained,
per-change log. `isv report` turns the log into the flow's health metrics:

- human decisions per change, teach-back coverage and first-pass rate, and skips without the
  human's explicit skip;
- explain requests per change;
- review rounds, rounds skipped, and reviewer precision;
- the share of findings that remove code;
- verdicts, stop-lines and overrides.

`isv note` records friction in one line.

**Retro** after each T2 change and monthly. Change at most three things, bump this document's
version, and record why in CHANGELOG.md.

## Versions

A change runs on the flow version it started under: `isv log change.started` records it as
`flow`, and the change keeps that version's rules until it closes, even after a newer one is
installed. Older versions are tagged `v<version>` in the isv repository. Releases apply to changes
started after them; only a fix for a defect that blocks work may reach an open change, noted in
its log. Changes started before 0.1.8 have no `flow` and finish under 0.1.7.

## Configuration

Project specifics live in `.isv/config.toml` (`isv init`): docs directory, limits, risk paths, required
PR sections, surface detectors, the docs content rules. Commit it, so every machine and session reads
the same rules. The skills and this method stay project-agnostic.
