# Briefs and ADRs in one place, under one content standard

change: 20261217-docs-standard · tier: T2 · status: closed · flow: isv 0.3.2 · issue: #23

## In plain words
Every design-tier change keeps its brief in the repository, next to the code it describes, and
every ADR says which change and brief it came from. A new command, `isv check docs`, reads the
briefs and ADRs a branch adds and fails on secrets, infrastructure identifiers, email addresses,
local paths, the wrong language or blocked names, citing file and line. The same command fails a
change with no brief, a closed brief that does not say whether an ADR was written, and an ADR that
does not name its change. `slice` and `verify` run it, so a failure stops the pull request.

## Problem
Evidence from seven pilot repositories, 80 logged T2 changes (counts measured 2026-12-17):

- 33 briefs exist only in a git-ignored folder on one machine, 26 are tracked, and 14 changes that
  were not abandoned have no brief anyone could find. The host's own instructions said "put
  documents in a private folder" while `frame` said `docs_dir`; neither names the other, and two
  agents chose differently on the same day. `docs_dir` takes three values across repositories, and
  seven of ten repositories do not commit `.isv/config.toml`, so another machine uses the default.
- Of 41 shipped T2 changes, 10 have an ADR that names the change, 6 record "no ADR" with a reason,
  and 25 say nothing: "judged unnecessary" and "forgotten" look the same. ADRs run 18 to 106 lines;
  the long ones repeat their brief.
- Tracked briefs and ADRs contain cloud account IDs, a public IP address with ports, identity-pool
  IDs, people's names and honorifics, and two languages. The untracked briefs add personal email
  addresses and local machine paths. No secret values were found.

## Out of scope
- Cleaning briefs or ADRs already committed anywhere, moving untracked briefs, rewriting history.
- CI in user repositories (a repository may run `isv check docs` in its own CI).
- New log events or log fields; `isv/events.py` and `isv/guard.py` stay untouched.
- Gating checks by flow version in the CLI: under ADR 0004 a change follows the skill text of the
  version it started under, and older skills never run `isv check docs`.
- Rollout in the pilot repositories (commit each config, add its `[docs]` section, align host
  instructions): done per repository after release, outside this change.

## How it works today
- [`skills/frame/SKILL.md`](../../skills/frame/SKILL.md) names the brief's path
  `<docs_dir>/<date>-<slug>.md`; [`isv/config.py`](../../isv/config.py) defaults `docs_dir` to
  `docs/designs`. Nothing writes or checks the file.
- `isv trace` ([`isv/cli.py`](../../isv/cli.py)) globs `docs_dir` in the main checkout only, so a
  brief elsewhere, on an unmerged branch, or missing goes unnoticed.
- `slice close` step 2 asks for a one-paragraph ADR in `adr_dir`, in the repository's own format,
  for decisions that are hard to reverse, surprising and a real trade-off. The brief template's
  Outcome has no ADR line, and nothing checks either.
- `isv check` has `pr-body`, `surface` and `risk` ([`isv/checks.py`](../../isv/checks.py)), run
  by the agent locally. The log's secret guard (`events.py`) only covers log fields, and treats
  prose such as "token:" as a secret, so it cannot scan documents.
- `isv init` writes `.isv/config.toml` and git-ignores the log; it does not say to commit the config.
- ADR 0004: a change follows the flow version it started under.

## Approach
`frame` writes the brief only under `docs_dir`, even when host instructions put documents
elsewhere, and the brief ships in the change's first pull request. One new check, `isv check docs`,
covers three things:

1. **Content** (`--base <ref>`): every line the branch adds to a file under `docs_dir`, or under
   `adr_dir` when it is set, is scanned. Lines that already existed are not, so nothing forces old
   cleanup.
2. **Brief exists** (`--change <id>`): a git-tracked file under `docs_dir`, in the current
   checkout, whose header line names `change: <id>`. It reads no log, so it gives the same answer on
   any machine. `isv trace` uses the same lookup.
3. **ADR record**, only when `adr_dir` is set: a brief the branch changes whose header says
   `status: closed` must have an Outcome line `ADR: <path>`, where that file exists and its
   `Change:` line names this change, or `ADR: none — <reason>`. Every ADR the branch adds names
   `Change: <id>` and `Brief: <path>` in its first five lines and stays within `adr_max_lines`
   (0, the default, means no cap; the config `isv init` writes sets 25, for repositories that use
   `isv template adr`).

```
frame ──writes──▶ <docs_dir>/<date>-<slug>.md      (tracked, in the first PR)
slice cut ─────── isv check docs --change <id> ──▶ tracked brief naming the change?
slice build ───── isv check docs --base <base> ──▶ content · ADR record · ADR shape
slice close ───── isv check docs --base <base> ──▶ Outcome has its ADR line
verify step 5 ─── isv check docs --base <base> ──▶ on the final head; each failure is IMPORTANT
```

Content classes, each reported as `FAIL <file>:<line> <class>` with secrets masked:
- secret values: key prefixes, private-key blocks, credentials in URLs, and a credential name
  assigned a value with a digit or 20+ characters (the bare word "token:" in prose passes);
- cloud account IDs and ARNs; identity-pool IDs;
- IPv4 and IPv6 addresses, except documentation ranges, loopback and unspecified addresses;
- email addresses, except `example.*` domains, `no-reply@` / `noreply@` senders, clone addresses
  and image names;
- local machine paths: `/Users/<name>/`, `/home/<name>/`, `C:\Users\<name>\` (a bare prefix
  passes);
- characters of a script other than `docs.language` (for `en`: Han, Hiragana, Katakana, Hangul);
- the words in `docs.blocked_words`.

A string listed in `docs.allow` passes where it appears exactly; the rest of its line is still
scanned. Settings live in the committed `.isv/config.toml`, read from the main checkout as today:
a branch that edits them takes effect once merged. `isv init` says to commit the file.

## Before / after
| Situation | Today | After |
|---|---|---|
| Host instructions say "documents go in a private folder" | Agent picks either | Brief goes under `docs_dir`, in the PR |
| T2 change reaches `slice cut` with no brief, or an untracked one | Nothing notices | `check docs --change` fails |
| Brief closes without an ADR | Silent | Outcome must say `ADR: <path>` or `ADR: none — <reason>` |
| ADR in a repository without a format | Any length, may not name its change | `isv template adr`; names change and brief; at most 25 lines (`isv init` default) |
| ADR in a repository with a long format | Same | Names change and brief; no cap (code default 0) |
| Brief mentions an account ID, a teammate or a local path | Merged | PR blocked at `slice build`; `verify` reports IMPORTANT |
| Cloud session on another machine | Default config, no checks | Same committed config, same checks, no log needed |

## Rejected alternatives
- Reuse the log's secret pattern — it flags prose ("token:") and lives on a risk path.
- Record the brief's path as a log field — the path follows from `docs_dir` and the slug; a schema
  change on a risk path for no new information.
- A secret-scanning dependency — isv is standard-library only (ADR 0002); a repository can add one
  to its own CI.
- One length cap for every ADR (ruled out in d1).
- A version gate inside the CLI — ADR 0004 already applies through the skills, and a second gate
  would disagree with it when `verify` runs on a pull request outside any change.
- Finding the brief by file name — a newer change with an older change's slug matches the wrong file.

## Decisions
| # | Question | Choice | Kind | Decided | Teach-back |
|---|---|---|---|---|---|
| r1 | Where do briefs live? | Tracked, under `docs_dir`, in the change's PR | one-way | ruled before framing | – |
| r2 | How is "no ADR" recorded? | Outcome line `ADR: <path>` or `ADR: none — <reason>` | reversible | ruled before framing | – |
| r3 | How is the standard enforced? | A check run by `slice` and `verify`; no per-repository CI | reversible | ruled before framing | – |
| r4 | Which language? | English, set per repository as `docs.language` | product | ruled before framing | – |
| d1 | Does the ADR line cap apply where a repository has its own format? | No: only to the isv template (`adr_max_lines`, 0 = none); naming the change applies everywhere | product | ruled | fail, then pass |
| d2 | Where does the blocked-names list live? | Committed config, `docs.blocked_words`; empty in public repositories | one-way | adopted | declined (explicit skip, after one fail) |
| d3 | Which lines are scanned? | Only lines the branch adds | reversible | agent-decided | – |
| d4 | Secret patterns? | Own value-shaped patterns in `checks.py`, plus credential assignments with a value; prose such as "token:" passes | reversible | agent-decided | – |
| d5 | What counts as "wrong language" for `en`? | Han, Kana, Hangul characters; other non-ASCII (—, →, é) passes | reversible | agent-decided | – |
| d6 | Exceptions? | Literal strings in `docs.allow`, exact match only; no inline markers | reversible | agent-decided | – |
| d7 | Which IPs and emails pass? | Documentation ranges (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24, 2001:db8::/32), loopback and unspecified addresses; `example.*`, no-reply senders, `git@host:` clone addresses and image names such as `logo@2x.png` | reversible | agent-decided (revised in slice 1 review) | – |
| d8 | Does the CLI gate by flow version? | No: ADR 0004 applies through the skills | reversible | agent-decided | – |
| d9 | How is the brief found? | Git-tracked file under `docs_dir` in the current checkout whose header names the change; `isv trace` uses it too | reversible | agent-decided | – |
| d10 | Version? | 0.4.0: a new command and a stricter `close` | reversible | agent-decided | – |
| d11 | ADR naming lines? | `Change:` and `Brief:` within the first five lines; an `ADR: <path>` must name this change | reversible | agent-decided | – |
| d12 | Where is config read? | The main checkout, as today; a branch's edits apply once merged | reversible | agent-decided | – |
| d13 | `adr_max_lines` default? | 0 (no cap) in code; 25 in the config `isv init` writes | reversible | agent-decided | – |
| d14 | Without `adr_dir`? | No ADR line required, no ADR scan; the Decisions table is the record | reversible | agent-decided | – |

## Surface budget
| New thing | Kind | Why an existing one can't do it |
|---|---|---|
| `isv check docs` (with `--change`) | CLI | `pr-body` reads PR bodies, `surface` lists budgeted additions, `risk` lists paths; none reads document content or the log's tier |
| `[docs]` `language`, `allow`, `blocked_words`, `adr_max_lines` | config | No existing key holds per-repository content rules; `surface.detectors` report allowed additions, not violations |
| `isv template adr` | template | No ADR template exists; repositories without a format invent one |

## Acceptance checks
- A1 `tests/test_skills.py`: `frame` says the brief goes only under `docs_dir` even when host
  instructions say otherwise; `isv init` output and README say to commit `.isv/config.toml` ·
  mutation: delete either sentence → red.
- A2 `tests/test_checks.py`: `check docs --change <id>` exits 1 with "no brief" when no file names
  the change, and when the only one is untracked or git-ignored; exits 1 when an older brief has the
  same slug but names another change; exits 0 for a tracked brief naming the change; `isv trace`
  lists the same file · mutations: accept untracked files; match by file name; keep `trace`'s old
  glob → each red.
- A3 with `adr_dir` set: a closed brief the branch changes fails without an ADR line, on bare
  `ADR: none`, on a path that does not exist, and on a path whose ADR names another change; it
  passes on `ADR: none — <reason>` and on an ADR naming this change. A draft brief, a closed brief
  the branch does not change, and any brief with `adr_dir` unset pass without the line · mutations:
  accept bare `none`; skip the change match; scan unchanged briefs → each red.
- A4 an added ADR without `Change:`/`Brief:` in its first five lines fails; a 30-line ADR fails at
  `adr_max_lines = 25` and passes at the code default; `isv template adr` output passes unchanged
  under 25 · mutation: skip the cap → red.
- A5 one fixture per content class fails with `<file>:<line> <class>`, including a credential
  assignment and an IPv6 address; the secret is masked in the output; a line the branch did not add
  is not reported; with `adr_dir` unset, an added file outside `docs_dir` is not scanned; these
  pass: `/Users/` alone, `token:` in prose, `no-reply@` and `example.com` addresses, `—`, `→`, `é`
  under `en`; a string in `docs.allow` passes while another violation on the same line still fails ·
  mutation: delete any one class → its fixture red.
- A6 `tests/test_skills.py`: `slice` cut, build and close run `isv check docs`; `verify` step 5 runs
  it on the final head even after a commit exempt from review, and reports failures as IMPORTANT ·
  mutation: delete any → red.
- A7 the branch passes `isv check docs --base origin/main` in this repository, this brief included ·
  mutation: add a line with a local machine path to this brief → red.
- A8 before release, on the last 30 days of brief and ADR changes in the pilot repositories: every
  class seen in the 2026-12-17 scan (account IDs, IPs, emails, local paths, other scripts, names)
  is found at least once, and at most 10% of hits are false positives. The PR reports counts only,
  no repository names or text · mutation: disable a class → its count is 0 → red.

## Slices
| # | Slice | Checks | Risk path | Depends on |
|---|---|---|---|---|
| 1 | `isv check docs --base`: content classes, `[docs]` config, `docs.allow` | A5, A7 | no | — |
| 2 | Brief and ADR record: `--change` and `isv trace` lookup, Outcome ADR line, ADR naming and cap, `isv template adr`, brief template's Outcome line | A2, A3, A4 | no | 1 |
| 3 | Wiring and release: `frame`, `slice`, `verify`, `init`, README, METHOD, CHANGELOG, commit this repository's own config, 0.4.0 | A1, A6, A8 | no | 2 |

## Outcome
Shipped in isv 0.4.0: #27 (content scan), #28 (brief lookup, ADR record and shape, `isv template
adr`), #29 (skills, `init`, docs, release). Every check ran and passed: A1, A6 in
`tests/test_skills.py`; A2–A5 in `tests/test_checks.py`, each with its named mutation red; A7
`docs: ok` on each slice; A8 on ten pilot repositories, 2,103 hits, every class from the problem
scan found, 5 false positives (0.2%; 8% of the pattern classes), counts in #29.
Deviations: d7 widened in review: loopback and the IPv6 documentation range name no real host,
and clone addresses and image names are not email addresses; the ADR line takes a plain path, as link parsing
failed review after review; A8's three scanner fixes removed five false-positive hits. #27 ran five
review rounds and #28 three, by the human's choice; each one's last fix merged unreviewed.
Follow-up: rollout per repository (commit each config, `[docs]` section, align host instructions).

ADR: docs/decisions/0005-briefs-and-adrs-are-committed-and-publishable.md
