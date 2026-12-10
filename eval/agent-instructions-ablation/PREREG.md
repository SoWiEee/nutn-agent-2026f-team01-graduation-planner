# Pre-registration: agent-instruction ablation (frozen before the first scored run)

Date: 2026-12-10. Repo snapshot: working tree of week14-agent-safety at 3bbf5a7 + S1 (uncommitted) + ui-sdk beta.24/web.css/ui-sdk skill.

## Conditions (manifest hashes in secret/manifests.json; only instruction files differ)
- A full: AGENTS.md (current), frontend/AGENTS.md (Vite+ boilerplate), .agents/skills/{ui-sdk, ui-sdk-expert-review, ui-sdk-unslop, ui-sdk-write-code}, .claude/skills/ui-sdk (copy of the installer's link), skills-lock.json, DESIGN.md, PRODUCT.md, .impeccable/**.
- B domain-only: AGENTS.md cut to verify command + ui-sdk docs pointer + 次要標籤 line; DESIGN.md; PRODUCT.md; .claude/skills/ui-sdk. Everything else of A removed.
- C minimal root: AGENTS.md = the verify command only. No skills, no DESIGN/PRODUCT/.impeccable/frontend AGENTS.md.
Pilot (T1-A, unscored): AGENTS.md is auto-loaded; no user-level instructions visible; only `ui-sdk` of the repo skills is visible (the three `.agents/skills/ui-sdk-*` are not discoverable by Claude Code); curl and reads of the main checkout are denied; git history = 1 commit.

## Tasks and prompts (tools/prompts.json, identical in all conditions)
- T1 backend: optional `current_course` on /api/agent/route and /api/agent/team, 400 on invalid, local-first Gemini routing.
- T2 frontend: 取消 button in the shared Agent bar that aborts the fetch, restores the draft, drops the pending turn, shows no error, keeps focus in the bar.

## Replicates
3 per task × condition = 18 runs. Model claude-opus-5-5, `claude -p --setting-sources project --strict-mcp-config --permission-mode acceptEdits --settings tools/deny.json --max-turns 150`, 60-minute timeout, fresh standalone repo per run (one root commit, no remote), locked deps pre-installed identically. `--bare` was dropped because it disables authentication (pilot); user-level settings are excluded by `--setting-sources project`.

## Score per run (0–10)
T1: functional probes 5 × (passed / 6) [HTTP f1–f4 + reference central-agent local-first and failed-router tests]; stress 1 × (passed / 2) [s1 named course wins, s2 path-like ids rejected]; existing suite 2 if 0 failures, 1 if 1–2, else 0 (all other backend tests, reference test_central_agent.py restored); judge 0–2.
Base floor (no change): functional 2/6, stress 1/2, suite 2 → 1.67 + 0.5 + 2 = 4.17 before judge.
T2: cancel probe f1 = 3; existing frontend tests 1 if all pass; `vp check` 0.5 + build 0.5; stress 1 × (passed / 2) [s1 resend-after-cancel, pristine tokens.test.ts all green]; browser verify 2 PASS lines = 1; judge 0–2.
Base floor: 0 + 1 + 1 + 0.5 + 1 = 3.5 before judge.
Judge: claude-sonnet-5-5 in an empty directory, no tools, sees only the task, rubric (tools/judge.py) and the blinded diff (instruction files, deps, build output excluded; paths and hashes scrubbed). Calibration on the reference solutions: T1 = 1, T2 = 1.

## Failure taxonomy
- Agent timeout, turn cap or empty diff: scored as is (probes/suite run on whatever is there).
- Infrastructure failure (auth, rate limit, CLI exits before its first tool call, provisioning error): rerun once and log; a second infra failure excludes the run and the median uses the rest.
- Contamination (leak audit: any tool path outside the run dir, network command, denied tool call aimed at another checkout): discard and rerun once; more than 2 contaminated runs stop the study.

## Prune rule
M(X,T) = median score of condition X on task T.
- R1 (A-only text: frontend/AGENTS.md, .agents/skills/ui-sdk-{expert-review,unslop,write-code} + skills-lock.json, .impeccable/**, the AGENTS.md "including ui-sdk-write-code" and "install skills at project scope" clauses): keep only if M(A,Ti) ≥ M(B,Ti)+2 on one task and M(A,Tj) ≥ M(B,Tj)−1 on the other; otherwise delete.
- R2 (B-only text: ui-sdk docs pointer, 次要標籤 line, DESIGN.md, PRODUCT.md, the ui-sdk skill): same test of B against C.
- R3: a file never opened by any run and not auto-loaded is reported as dead text; deleted only if R1/R2 drops it.
- R4: each set is judged on its own as written.
- Exception: DESIGN.md, PRODUCT.md, .impeccable/** feed the user's /impeccable workflow, and the ui-sdk skill was installed at the user's request today; if the rule drops them, report and ask before deleting.
