# <Title>

change: <YYYYMMDD-slug> · tier: T2 · status: draft | approved | closed · flow: isv <version>

## In plain words
<At most 5 sentences a newcomer to this codebase understands. No jargon.>

## Problem
<What is wrong or missing, for whom, and why now.>

## Out of scope
- <What this change deliberately does not do.>

## How it works today
<Short current-state primer: what exists, how a request flows, links to the key files.>

## Approach
<Prose. One small diagram. No file-by-file plan.>

## Before / after
| Situation | Today | After |
|---|---|---|
| <concrete scenario> | <behaviour> | <behaviour> |

## Rejected alternatives
- <Option> — <one-line reason>

## Decisions
| # | Question | Choice | Kind | Decided | Teach-back |
|---|---|---|---|---|---|
| 1 | <plain question> | <choice> | product / one-way / reversible | ruled / adopted / agent-decided | pass / fail / skipped |

## Surface budget
| New thing | Kind | Why an existing one can't do it |
|---|---|---|
| <name> | table / flag / RPC / service / dependency | <reason, naming what you checked> |

## Acceptance checks
- A1 <executable: command or test and the expected result> · mutation: <code change that turns it red>

## Slices
| # | Slice | Checks | Risk path | Depends on |
|---|---|---|---|---|
| 1 | <vertical slice, one PR> | A1, A2 | yes / no | — |

## Outcome
<Filled at close, at most 10 lines: what shipped (PR links), each deviation from this brief and why, follow-ups.>

ADR: <path to the ADR naming this change> | ADR: none — <reason>   (when the repository sets adr_dir)
