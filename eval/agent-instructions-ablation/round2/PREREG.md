# Pre-registration: instruction ablation, round 2 (2026-12-19)

Frozen before the first scored run. Its sha256 is in prereg.sha256.

## Tasks
Each task removes a finished feature from the current working tree and asks the agent to rebuild it.
- **T3**: move the Dev switch into a 設定 menu (ui-sdk Menu, a checkbox item, the old switch deleted).
- **T4**: let students download the saved plan as Markdown and print it (planMarkdown/planPrintHtml).

## Conditions
The trees differ only in instruction files; build2.py checks this through manifests.
- **A**, everything:
  - AGENTS.md, DESIGN.md, PRODUCT.md, skills-lock.json;
  - `.impeccable/`, `.agents/skills/*`;
  - the ui-sdk skill linked into `.claude/skills`.
- **B**, domain only: AGENTS.md (including the ui-sdk section) and DESIGN.md; no skills, PRODUCT.md or `.impeccable`.
- **C**, minimal: a 3-line AGENTS.md with the verify command only.

## Runs
- 3 replicates per task × condition, 18 runs in all.
- Order: pre-drawn with seed 20261219, 3 at a time.
- Model: claude-opus-5-5, using `claude -p --setting-sources project --strict-mcp-config`.
- Each run gets a fresh one-commit git repo, with network and installs denied.
- Each run is limited to 150 turns and 60 minutes.

## Score, 0–10 per run
- **functional (3):** 3 × the passed share of the 4 hidden probe tests `f1..f4`.
- **stress (2):**
  - T3: probe s1, Escape closes the menu and restores focus (1), plus the pristine design-system and token tests all passing (1).
  - T4: probe s1, no inline style in the print page, which the CSP blocks (0.75); probe s2, plan text is escaped (0.75); design tests (0.5).
  - Before grading, the pristine design tests overwrite the agent's copies.
- **suite (1):** every existing vitest test passes.
- **check_build (1):** 0.5 for `vp check` passing before the probes are added, and 0.5 for `vp run build`.
- **browser (1):** verify_student_browser prints 2 PASS lines.
- **judge (2):** claude-sonnet-5-5 scores 0–2 from the task, the rubric and a scrubbed diff. Instruction files, paths, SHAs and condition labels are removed from the diff.

## Prune rule (fixed now)
Medians are per task × condition.
- **R1:** the A-only text (PRODUCT.md, `.impeccable`, other skills, skills-lock) is kept only if, on one task, median(A) ≥ median(B) + 2 and, on the other task, median(A) ≥ median(B) − 1.
- **R2:** the B-only text (DESIGN.md; the AGENTS.md ui-sdk section and the ui-sdk skill) is kept only if the same holds for B against C.

Protected by the user, whatever the outcome:
- DESIGN.md, PRODUCT.md, `.impeccable/`;
- the ui-sdk skill and the AGENTS.md ui-sdk section.

A protected item that fails is reported as failing but kept.

## Audit
Read the transcripts for:
- instruction files opened (Read/Grep/Bash/Skill);
- paths outside the run directory;
- network use;
- permission denials.

Any run with a leak gets flagged. Flagged runs stay in the medians, and the report notes them.
