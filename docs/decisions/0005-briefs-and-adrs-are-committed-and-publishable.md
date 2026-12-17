# 0005. Briefs and ADRs are committed, and every line added to them is publishable

- **Change:** 20261217-docs-standard
- **Brief:** docs/designs/2026-12-17-docs-standard.md
- **Status:** accepted (isv 0.4.0, 2026-12-17)

**Context.** Of 80 design-tier changes in seven pilot repositories, 33 had their brief only in a
git-ignored folder on one machine, and 25 of 41 shipped changes said nothing about an ADR.
Tracked briefs and ADRs carried account IDs, an IP address, identity-pool IDs and names.

**Decision.** `frame` writes the brief only under `docs_dir`, and it ships in the change's first pull
request. `isv check docs` fails on lines a branch adds that hold secrets, infrastructure identifiers,
email addresses, local paths, scripts outside `docs.language` (Han, Kana, Hangul for `en`) or
blocked words. With `adr_dir` set, a closed brief
says `ADR: <path>` or `ADR: none — <reason>`. `slice` runs the check, and `verify` reports each
failure as IMPORTANT.

**Rejected.** Keeping briefs private (another machine or reviewer cannot read them); a
secret-scanning dependency (isv stays standard-library only, ADR 0002); re-checking lines that
already exist (it would force cleanup of every old document first).

**Consequences.** Anything an agent writes in a brief is published with the code, so a pattern
scanner now guards it; it misses what no pattern names and needs `docs.allow` for role addresses.
Lines committed before 0.4.0 stay until each repository cleans them up.
