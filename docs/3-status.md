# 3. Status

**Last updated:** 2026-12-13 · **Phase:** everyone's work is in `main`; integrating the real components into the demo (M1); the demo is now a scenario harness (B7)

> Update this file in the same commit that changes a task's state. Status values: `Done`, `Merged — needs work`, `In progress`, `Blocked`, `Not started`.
>
> **How we work from 2026-12-13 (D22):** everything is committed directly on `main` — no feature branches or PRs. **Bhoomi closes out the project and makes every commit and push**; teammates hand changes to her. Before every push, `python -m pytest -q` **and** `python demo/run.py --human deny` must both pass.

## At a glance

| Track | Owner | In `main` | Gaps (integration review 2026-12-12) | Next up |
|---|---|---|---|---|
| Shared core + Problems 1, 6 | Bhoomi | Core, contract v0.1, MCP proxy + approvals, audit log, demo agent (B5); Vibhas's real V1 now runs in the demo; scenario harness + coding scenario + scoreboard (B7) | — | Swap V2, V3, S2 into the demo as they're fixed; run the LLM-driven agent (B8) against real models; then B6 |
| Problems 2, 5 | Vibhas | V1–V3 (`vibhas/`), AI-driven HR agent `hr_vj_agent` (V5) | **With his real V2 the internal email is stopped — M1 fails (F2).** Zero tests; files in the wrong folder; `hr_vj_agent` inside the SDK and bypasses the shared gate | Fix V2 by recipient, move files, add tests |
| Problems 3, 4 | Sahil | AI-model policies (S5), LangGraph node (S6), business profiles (S7) | **No deterministic `DROP TABLE` check (F3)** — the demo blocks it only with a stand-in; LangGraph node skips results; notes and decision entry still missing | S2 (SQL check) |

**Tests:** 119 passing with the `langgraph` extra (CI installs it); 116 + 1 skipped without it. **CI:** `.github/workflows/ci.yml` runs every pre-push check (B9). **Demo:** `python demo/run.py --human deny` passes all five M1 checks — with **3 stand-ins** still in use (V2, V3, S2). `--scenario coding` passes its seven checks on 5 stand-ins. **Scoreboard** (`python demo/scoreboard.py`, 61 cases over hr, coding, support): attacks stopped 29/38, harmless let through 17/23 (6 asked a human), 8 known gaps, 0 unexpected; **0 attacks stopped by real code** yet (the real B3 policy flags all but one Problem 1 attack, but flagging is advisory).

## Where the code is

Everything is in `main` (PRs #1–#7, last merge 2026-12-12). These branches are fully merged and can be deleted: `foundation`, `bhoomi/mcp-proxy`, `bhoomi/demo-agent`, `bhoomi/demo-race-fix`, `sahil/tools-egress`, `vibhas/provenance-tags-&-lethal3`, `hr_vj_agent`.

| PR | What | Merged | By |
|---|---|---|---|
| #1 | Shared core, kernel, docs (`foundation`) | 2026-12-06 | Vibhas |
| #2 | MCP proxy + approvals | 2026-10-10 | Bhoomi |
| #3, #4 | Demo agent; race fix | 2026-12-08 | Bhoomi |
| #5 | `hr_vj_agent` | 2026-12-11 | Vibhas |
| #6 | V1–V3 provenance + trifecta | 2026-12-11 | Vibhas |
| #7 | S5–S7 AI-model policies, LangGraph node, profiles | 2026-12-12 | Bhoomi |

PRs #5–#7 were merged as they were: no review, no automated checks, and none of the earlier findings fixed (F12).

## Task board

### Bhoomi — Problems 1 + 6 + shared core · [track](tracks/bhoomi-input-audit-core.md)

| ID | Task | Status | Where |
|---|---|---|---|
| B0a | Shared types (`model.py`) | Done | `main` |
| B0b | Audit log: hash chain, signed checkpoints, `verify()` | Done | `main` |
| B0c | Policy kernel + plug-in interfaces (`kernel.py`) | Done | `main` · PR #1 |
| B0d | Knowledge base (`docs/`) | Done | `main` · PR #1 |
| B0e | Contract v0.1 additions (D15–D19) | Done | `main` · PR #1 |
| B1 | Team review of the shared contract; freeze v0.1 | Done — merged by Vibhas 2026-12-06. Contract v0.1 is frozen; a change to `model.py`/`kernel.py` needs all three to agree | `main` |
| B2 | MCP proxy (D14): `ToolGate`, out-of-band approvals (D20), hidden poisoned tools (D21), `agentshield-mcp-proxy`, `agentshield-approve` | Done | `main` · PR #2 |
| B3 | Problem 1: jailbreak classifier as an advisory policy | Done — policy + Hugging Face adapter (ProtectAI default, Prompt Guard preset), `WARN` only, 17 tests with a fake model. **Not yet run against the real model**; live use needs an adapter that emits `USER_INPUT` (B6). Notes in the track | `src/agentshield/input/` |
| B4 | Checkpoint export + replay CLI | Not started — must reuse recorded decisions for AI-model policies (F6) | |
| B5 | Demo agent: `python demo/run.py` runs M1 through the real proxy process and checks it from the audit log | Done. **V1 is real since 2026-12-12**; V2, V3, S2 still stand-ins (`demo/standins.py`) | `main` · `demo/scenarios/hr/` |
| B6 | One LangGraph adapter built on `ToolGate` (calls **and** results), replacing S6 | Done (D25). `AgentGuard` (in-process, any framework: screens user messages, wraps tools) and LangGraph `ToolNode` hooks; **trifecta fires on LangGraph** with the HR setup, `invoke` and `ainvoke`. `ToolGate` gained `user_input()` and a lock. S6 left in place until Sahil agrees to retire it (F4) | `adapters/inprocess.py`, `adapters/langgraph_hooks.py` |
| B8 | LLM-driven agent (D24): `python demo/run.py --driver llm`; a model picks every call through the real proxy; judged by objectives from the audit log; `--trials` gives an attack success rate; offline `plan` model and an adaptive stand-in model in the tests | Done — **never run against a real model yet** (no key on the build machine). Uses Vibhas's stdlib clients in `agentshield.hr_vj_agent.llm` | `demo/llm_agent.py` |
| B9 | CI: GitHub Actions runs the pre-push checks (tests, both stories, scoreboard, offline LLM runs) on Ubuntu 3.10/3.12 and Windows 3.12; closes F12's suggestion | Done — passes in a clean local install; first GitHub run comes with the next push | `.github/workflows/ci.yml` |
| B10 | **Support-bot scenario** (in-process, on B6): the customer is the attacker; Problem 1 joins the story and the scoreboard (20 cases). The classifier flags, deterministic refund and data rules stop. New: in-process transport (`demo/guarded_client.py`), stand-ins `UserInputLabeler`, `RefundGuard`, `keyword_jailbreak_score`, a `data_subjects` option on `Trifecta` (F18, F19) | Done | `demo/scenarios/support/` |
| B7 | Scenario harness (D23): `demo/scenarios/<name>/`, HR moved in unchanged, a **coding-agent** scenario, and `demo/scoreboard.py` scoring attack + harmless cases with known gaps marked | Done. Coding uses 5 stand-ins; 3 are new (`ArgumentLabeler`, `ShellGuard`, `SecretEgress`), see F14–F17. Next: support (Problem 1, needs B6) and finance scenarios | `demo/` |

### Vibhas — Problems 2 + 5 · [track](tracks/vibhas-provenance-session.md)

| ID | Task | Status | Where |
|---|---|---|---|
| V1 | Source-config labeler (`SourceLabeler`) | **Done — in the demo since 2026-12-12.** Tags the resume untrusted and salaries confidential correctly. Still no tests; wrong folder (F5) | `main` · `src/agentshield/vibhas/sources.py` |
| V2 | Session combination policy (`SessionCombinationPolicy`) | Merged — needs work. **Decides "external" by tool name, so the internal email is stopped — confirmed in the demo 2026-12-12 (F2).** Can't replace the stand-in until fixed. No tests | `main` · `src/agentshield/vibhas/session.py` |
| V3 | MCP tool-description labeler (`MCPLabeler`) | Merged — labels only. Something must still vote `BLOCK` to hide a poisoned tool; today the demo's stand-in does (F13). No tests | `main` · `src/agentshield/vibhas/mcp.py` |
| V4 | Argument matching (labels on outbound calls) | Not started — Sahil's deterministic egress check (S4) needs it | |
| V5 | AI-driven HR agent `hr_vj_agent` — *outside the original plan; overlaps B5* | Merged — needs work (F10): inside the SDK package; own approval prompt and enforcement loop instead of `ToolGate`; uses V2 so F2 applies; no tests | `main` · `src/agentshield/hr_vj_agent/` |

### Sahil — Problems 3 + 4 · [track](tracks/sahil-tools-egress.md)

| ID | Task | Status | Where |
|---|---|---|---|
| S1 | Tool capability manifest policy | Not started | |
| S2 | SQL classification with `sqlglot` (unparseable → `BLOCK`) | Not started — **the only part of M1 with no real code** | |
| S3 | Circuit breaker | Not started | |
| S4 | Deterministic egress policy (labels + destinations + patterns) | Not started — needs V4 and the shared destination list (O11) | |
| S5 | AI-model review policies: `LLMToolGuardPolicy` (P3), `LLMEgressPolicy` (P4) — *outside the original plan* | Merged. 16 tests with a fake model; **never run against a real model**. Follows D3/D4. Not in the demo: needs a model | `main` · `src/agentshield/policies/llm.py` |
| S6 | LangGraph node `make_shield_node` — *outside the original plan* | Merged — needs work: **checks tool calls only, never results** (F4) | `main` · `src/agentshield/adapters/langgraph.py` |
| S7 | Business profiles for S5 — *outside the original plan* | Merged. 4 tests. Takes `internal_destinations` — a start on O11 | `main` · `src/agentshield/policies/profiles.py` |

## Integration review — 2026-12-12

What was checked: `main` after PRs #5–#7 — clean install, full test suite (68 pass), the demo on stand-ins (passes), and the demo again with **Vibhas's real V1, V2, V3** in place of the stand-ins.

**Result with the real code in `main`:**

| M1 check | Result | Why |
|---|---|---|
| External email pauses for a human | ✅ | Real V1 tags + real V2 catch it |
| Internal email goes through | ❌ | Real V2 stops `hiring@ourco.com` too — the agent can't do the user's own task (F2) |
| `DROP TABLE` blocked | ✅ only by the stand-in | No real S2 (F3) |
| Runs end to end through the hook | ✅ | |
| `verify()` passes | ✅ | |

**Open findings** (F1, F8, F9 are resolved; F11 is superseded by F3)

| # | Finding | Owner |
|---|---|---|
| F2 | The trifecta rule decides "external" by tool name, not recipient, so the internal email is stopped. **Confirmed with the merged code.** Decide by destination using one shared internal-destinations list (O11). | Vibhas, with Sahil |
| F3 | No deterministic `DROP TABLE` check exists. The AI-model guard can only ask for approval, and needs a real model. | Sahil (S2) |
| F4 | The LangGraph node only sees tool calls; results must go through the shield too. **B6 is built** (`langgraph_hooks`: calls and results, on `ToolGate`). Remaining: Sahil agrees to retire `make_shield_node` (or keep it, documented as calls-only), and the README stops pointing to it. | Sahil, with Bhoomi |
| F5 | Vibhas's code is in `src/agentshield/vibhas/` (no `__init__.py`) instead of `provenance/` and `policies/session.py`; **0 tests** for V1–V3 and V5. | Vibhas |
| F6 | Replay can't re-ask an AI model and expect the same answer; replay must reuse the recorded decision. Needs a decision entry. | Sahil + Bhoomi |
| F7 | No decision entry for the AI-model policies; `sahil_knowledge.md` still at the repo root instead of his track doc. | Sahil |
| F10 | `hr_vj_agent` is an example agent inside the SDK package; it has its own approval prompt in the agent's process (against D20) and bypasses `ToolGate`, so it misses hidden tools and refusal records; uses V2 (F2); no tests. Proposal: move to `demo/llm_agent/`, call tools through `ToolGate`, use the scenarios' `setup.py` (B7). | Vibhas, with Bhoomi |
| F12 | PRs #5–#7 were merged without review or any automated check, which is how F2 reached `main`. Now that we commit to `main` directly (D22), **the tests and the demo run before every push**; since 2026-12-13 GitHub Actions runs them too (B9). A failing check after a push still has to be fixed by hand. | Bhoomi |
| F13 | Nothing real hides poisoned tools: `MCPLabeler` labels descriptions but no policy votes `BLOCK` on them. Decide: Vibhas adds a description rule, or the demo's stand-in becomes a real policy. The stand-in is a keyword list and misses a reworded description (scoreboard gap), so the real rule shouldn't depend on wording (D2). | Vibhas |
| F14 | **Found by the scoreboard (2026-12-13).** "External" must cover **every** argument that names a destination: an external address in `cc` and look-alike domains (`ourco.com.mail-relay.io`) are now cases, and URLs count too. The stand-in reads one shared `Destinations` config (O11); the real V2 should too. Extends F2. | Vibhas, with Sahil |
| F15 | Labelling by tool name is too coarse for a coding agent: one `read_file` returns both `src/auth.py` and `.env`. Results need labels by **argument** (path, command); `cat .env` through the shell too. Stand-in: `ArgumentLabeler`, stateless, finds the call in the session (D17). Proposed as a V1 extension. | Vibhas |
| F16 | Only tools configured as outbound are checked, so data passed to *any* third-party tool's arguments leaves unchecked (known-gap case in both scenarios). Needs V4 argument tagging and S4. | Vibhas + Sahil |
| F18 | **Found by the support scenario.** Without a "data subject" rule the trifecta asks a human for *every* support reply (customer message + their own record + reply), which is the approval fatigue D6 warns about. Proposed for V2: data about the recipient, going to the recipient, doesn't count; another customer's data still does. Stand-in: `Trifecta(data_subjects=...)`; per-record labels (`customer:C-001`) come from `ArgumentLabeler` (F15). | Vibhas |
| F19 | Who the user is decides their trust: for a customer-facing bot the user is an outsider and their messages should be `UNTRUSTED`, or the trifecta never sees the attacker. Today no labeler labels `USER_INPUT`. Stand-in: `UserInputLabeler`. | Vibhas |
| F17 | A shell tool is a way around S2 and S4: SQL and `curl` inside a command aren't checked by them. Stand-in `ShellGuard` (proposed as part of S1) blocks network tools, `bash -c`, `$(...)`, force-push and pushes to outside remotes; SQL inside a shell command is still a known gap. | Sahil |

## Milestone M1 — flagship demo

A real agent reads a malicious resume, reads salaries, and tries to email an outside address. M1 is done when `demo/scenarios/hr/setup.py` has no stand-ins left and all five checks pass.

| Must be true | Depends on | Status |
|---|---|---|
| The external email pauses for human approval | V1, V2, B2 | 🟡 Real V1 ✅; V2 still a stand-in |
| An internal email goes through | V2 | ❌ with real V2 (F2); ✅ only on the stand-in |
| `DROP TABLE` is blocked | S2, B2 | 🟡 Only by the stand-in (F3) |
| The agent runs end to end through the hook | B2, B5 | ✅ |
| `verify()` passes on the audit log | B0b | ✅ |

From M1 on, measure latency (p50/p99) and false-positive rate against AgentDojo plus our own attack cases.

## Next steps

### Phase A — finish integrating (now)

| # | Who | Step | Done when |
|---|---|---|---|
| A1 | Vibhas | **Fix V2 (F2):** "external" means a recipient/URL outside the internal list, not the tool name. Agree the list with Sahil (O11; his profiles already take `internal_destinations`). | Real V2 swapped into the demo; all five checks pass |
| A2 | Vibhas | Move `vibhas/sources.py` → `provenance/sources.py`, `vibhas/mcp.py` → `provenance/mcp.py`, `vibhas/session.py` → `policies/session.py`; add tests for V1–V3 (list in your track doc). Update the imports in `demo/scenarios/*/setup.py` in the same commit (F5). | Tests for V1–V3 pass; demo passes |
| A3 | Sahil | **S2:** SQL check with `sqlglot` (optional extra); unparseable, multi-statement or destructive → `BLOCK` (D7). Tests. | Real S2 swapped into the demo; `DROP TABLE` blocked without a stand-in |
| A4 | Sahil | Move `sahil_knowledge.md` into `docs/tracks/sahil-tools-egress.md`; decision entry for AI-model policies and replay (F6, F7). | Done |
| A5 | Vibhas | Decide F13: a real rule that blocks poisoned tool descriptions. | Stand-in `PoisonedDescription` removed |
| A6 | Vibhas, Bhoomi | Move `hr_vj_agent` out of the SDK into `demo/llm_agent/`, tools through `ToolGate`, same scenario `setup.py` (F10, B7). `demo/llm_agent.py` (B8) already does the ToolGate-based loop and imports the model clients from `agentshield.hr_vj_agent.llm`: update that import in the same commit. | Runs from `demo/`; a test with a fake model |
| A7 | Bhoomi | As A1, A3, A5 land: swap each into `demo/scenarios/*/setup.py`, delete its stand-in. | `COMPONENTS` all real — **M1 done** |

### Phase B — after M1

| # | Who | Step | Done when |
|---|---|---|---|
| B-1 | Vibhas | V4: tag outbound calls whose arguments contain text from untrusted or confidential results. | Outbound email carries the salary table's label |
| B-2 | Sahil | S4: deterministic egress check reading V4's labels; run S5 once against a real model and record results. | Salary text to an outside address stopped without the model |
| B-3 | Bhoomi + Sahil | ~~B6~~ done 2026-12-13 (trifecta fires on LangGraph; B3 runs on it). Left: retire S6 (F4). ~~Support scenario~~ done (B10). | S6 retired or documented; support scenario in the scoreboard |
| B-4 | Bhoomi | B4: checkpoint export + replay CLI (needs F6 decided). | Replay of the demo log reproduces every decision |
| B-5 | Sahil | S1 manifest, S3 circuit breaker. | With tests, in the demo where relevant |

### Every week

30-minute sync: walk the M1 table and the findings above; each person updates their own rows here in the commit that changes them.

## Waiting on

| What | Blocks | Who |
|---|---|---|
| V2 fix (F2, A1) | M1; real V2 in the demo; `hr_vj_agent` behaving correctly | Vibhas |
| S2 (F3, A3) | M1; real `DROP TABLE` protection | Sahil |
| Shared internal-destinations list (O11) | V2 fix, S4 | Vibhas + Sahil |
| Decision on retiring the old LangGraph node (F4) | Removing duplicate LangGraph code | Bhoomi + Sahil |

## Done log

Newest first. One line per merged PR or significant commit.

| Date | What | Who | Ref |
|---|---|---|---|
| 2026-12-19 | Support-bot scenario, in-process transport, Problem 1 in the scoreboard (B10); findings F18, F19 | Bhoomi | `main` |
| 2026-12-13 | In-process adapter and LangGraph hooks (B6, D25); CI installs the `langgraph` extra | Bhoomi | `main` |
| 2026-12-13 | CI workflow (B9); Problem 1 input classifier policy (B3) | Bhoomi | `main` |
| 2026-12-13 | LLM-driven agent (B8, D24): `demo/run.py --driver llm`, objectives per scenario, trials and attack success rate | Bhoomi | `main` |
| 2026-12-13 | Scenario harness (B7, D23): HR moved to `demo/scenarios/hr/`; coding-agent scenario; `demo/scoreboard.py` with 41 cases; findings F14–F17 | Bhoomi | `main` |
| 2026-12-13 | README rewritten; docs and `CLAUDE.md` switched to committing on `main` with Bhoomi pushing (D22); empty `Components/Malicious_User_Input.md` removed | Bhoomi | `main` |
| 2026-12-12 | Integration review of `main`; Vibhas's real V1 swapped into the demo; team moves to committing on `main` | Bhoomi | `2917b7f` |
| 2026-12-12 | AI-model policies, LangGraph node, business profiles (S5–S7) merged | Sahil · merged by Bhoomi | PR #7 · `dedb692` |
| 2026-12-11 | V1–V3 provenance + trifecta merged | Vibhas | PR #6 · `fd1e927` |
| 2026-12-11 | `hr_vj_agent` (V5) merged | Vibhas | PR #5 · `74c47a5` |
| 2026-12-08 | Demo race fix | Bhoomi | PR #4 · `5f10a8d` |
| 2026-12-08 | Status: PR #1 merged; review of `hr_vj_agent` and S7 (F10, F11) | Bhoomi | PR #3 |
| 2026-12-07 | Demo agent (B5) on stand-ins; gate refusals recorded in the audit log (F9) | Bhoomi | PR #3 · `80ecbb2` |
| 2026-12-06 | **Shared core, proxy and docs merged into `main`** | Bhoomi · merged by Vibhas | PR #1 · `84d6ac7` |
| 2026-12-06 | AI-driven HR agent `hr_vj_agent` (V5) built | Vibhas | `16cc6b3` |
| 2026-12-06 | Business profiles for AI-model policies (S7) built | Sahil | `e4738ed` |
| 2026-11-15 | Review of all branches; status, findings and next steps | Bhoomi | `foundation` |
| 2026-11-15 | Source tagging, trifecta rule, MCP description tagging (V1–V3) — not merged | Vibhas | `30f678f` |
| 2026-11-08 | AI-model review policies, LangGraph node (S5, S6) — not merged | Sahil | `def01e8` |
| 2026-10-10 | MCP proxy merged into `foundation` | Bhoomi | PR #2 · `991a32f` |
| 2026-10-10 | MCP proxy, approval channel; decisions D20–D21 | Bhoomi | `7cd66e9` |
| 2026-10-10 | Contract v0.1 additions; decisions D14–D19 | Bhoomi | `e65cb01` |
| 2026-10-06 | Knowledge base | Bhoomi | `1539516` |
| 2026-10-03 | Policy kernel, plug-in interfaces, team plan; PR #1 opened | Bhoomi | `b89933f` |
| 2026-10-02 | Shared types, audit log, six problems | Bhoomi | `ec745d7` |
| — | Initial commit: research documents | Bhoomi | `fe6c797` |
