# 3. Status

**Last updated:** 2026-12-08 · **Phase:** core merged into `main`; demo agent in review on stand-ins; teammates' work not yet in PRs

> Update this file in the same PR that changes a task's state. Status values: `Done`, `Built — not merged`, `In review`, `In progress`, `Blocked`, `Not started`.

## At a glance

| Track | Owner | Done / built | Gaps found in review | Next up |
|---|---|---|---|---|
| Shared core + Problems 1, 6 | Bhoomi | Core, contract v0.1, MCP proxy + approvals — **in `main`** (PR #1). Demo agent (B5) on stand-ins — PR #3 | — | Merge PR #3; swap real V1–V3, S2 into the demo as they merge |
| Problems 2, 5 | Vibhas | V1–V3 (branch, no PR); AI-driven HR agent `hr_vj_agent` (V5, outside the plan, no PR) | Internal email is wrongly stopped; no tests; files outside the agreed folders; `hr_vj_agent` can't run on its own branch (F10) | PR for V1–V3 on `main` with tests and the F2 fix; agree where V5 goes |
| Problems 3, 4 | Sahil | AI-model review policies (S5), LangGraph node (S6), business profiles (S7) — all outside the original plan, no PR | The hard rules (S1, S2) aren't built, so `DROP TABLE` is not truly blocked; LangGraph node skips tool results | PR on `main` now; then SQL check (S2) |

**Tests:** 44 passing on `main`; 48 on `bhoomi/demo-agent` (PR #3).

## Where the code is

`main` has the shared core, the MCP proxy and the docs (PR #1, merged 2026-12-06). Everything else is on branches:

```
main ......................................... core + proxy + docs
 ├─ bhoomi/demo-agent ........................ PR #3 → main, open
 ├─ hr_vj_agent .............................. 16cc6b3 · 2026-12-06 · no PR (Vibhas)
 └─ sahil/tools-egress ....................... e4738ed · 2026-12-06 · no PR
     └─ vibhas/provenance-tags-&-lethal3 ..... 30f678f · 2026-11-15 · no PR
```

`foundation` is fully merged and should be deleted; branch from `main`. Vibhas's provenance branch was made from Sahil's, so merging it also merges Sahil's. Merge order matters — see [Next steps](#next-steps).

## Task board

### Bhoomi — Problems 1 + 6 + shared core · [track](tracks/bhoomi-input-audit-core.md)

| ID | Task | Status | Where |
|---|---|---|---|
| B0a | Shared types (`model.py`) | Done | `main` · `ec745d7` |
| B0b | Audit log: hash chain, signed checkpoints, `verify()` | Done | `main` · `ec745d7` |
| B0c | Policy kernel + plug-in interfaces (`kernel.py`) | Done | `main` · PR #1 |
| B0d | Knowledge base (`docs/`) | Done | `main` · PR #1 |
| B0e | Contract v0.1 additions (D15–D19) | Done | `main` · PR #1 |
| B1 | Team review of the shared contract; freeze v0.1 | Done — PR #1 merged by Vibhas 2026-12-06 (no written review). Contract v0.1 is now frozen: changes need their own PR | PR #1 |
| B2 | MCP proxy (D14): `ToolGate`, out-of-band approvals (D20), hidden poisoned tools (D21), `agentshield-mcp-proxy`, `agentshield-approve` | Done | `main` · PR #2 |
| B3 | Problem 1: jailbreak classifier as an advisory policy | Not started — needs an adapter that emits `USER_INPUT` (B6) | |
| B4 | Checkpoint export + replay CLI | Not started — must reuse recorded decisions for AI-model policies (see S5) | |
| B5 | Demo agent: `python demo/run.py` runs M1 through the real proxy process and checks it from the audit log | In review — runs on **stand-ins** for V1, V2, V3, S2 (`demo/standins.py`); swap each as it merges | PR #3 · `demo/` |
| B6 | One LangGraph adapter built on `ToolGate` (calls **and** results), replacing S6 | Not started — agree with Sahil | |

### Vibhas — Problems 2 + 5 · [track](tracks/vibhas-provenance-session.md)

| ID | Task | Status | Where |
|---|---|---|---|
| V1 | Source-config labeler (`SourceLabeler`) | Built — not merged. Matches the contract; unknown sources default to untrusted. No tests. | `30f678f` · `src/agentshield/vibhas/sources.py` |
| V2 | Session combination policy (`SessionCombinationPolicy`) | Built — not merged. **Too strict:** treats every call to a listed tool as external, so an email to `hiring@ourco.com` is stopped too. No tests. | `30f678f` · `src/agentshield/vibhas/session.py` |
| V3 | MCP tool-description labeler (`MCPLabeler`) | Built — not merged. No tests. | `30f678f` · `src/agentshield/vibhas/mcp.py` |
| V4 | Argument matching (labels on outbound calls) | Not started — Sahil's deterministic egress check (S4) needs it | |
| V5 | AI-driven HR agent `hr_vj_agent` (OpenAI, Gemini, Claude, Ollama; reads real resume files) — *added outside the original plan; overlaps B5* | Built — no PR. Doesn't run on its own branch; see F10 | `16cc6b3` · `src/agentshield/hr_vj_agent/` |

### Sahil — Problems 3 + 4 · [track](tracks/sahil-tools-egress.md)

| ID | Task | Status | Where |
|---|---|---|---|
| S1 | Tool capability manifest policy | Not started | |
| S2 | SQL classification with `sqlglot` (unparseable → `BLOCK`) | Not started — **needed for M1** | |
| S3 | Circuit breaker | Not started | |
| S4 | Deterministic egress policy (labels + destinations + patterns) | Not started — needs V4 and the shared destination list (O11) | |
| S5 | AI-model review policies: `LLMToolGuardPolicy` (P3), `LLMEgressPolicy` (P4) — *added outside the original plan* | Built — not merged. 16 tests with a fake model; **never run against a real model**. Follows D3/D4: votes at most `REQUIRE_APPROVAL`, fails closed. | `def01e8` · `src/agentshield/policies/llm.py` |
| S6 | LangGraph node `make_shield_node` — *added outside the original plan* | Built — not merged. **Checks tool calls only; tool results never pass through the shield**, so nothing gets tagged and the trifecta can't fire on this path. Sits in `adapters/` (Bhoomi's area). | `def01e8` · `src/agentshield/adapters/langgraph.py` |
| S7 | Business profiles for S5 (recruiting, ecommerce, finance, healthcare) — *added outside the original plan* | Built — not merged. Takes `internal_destinations` when built — a start on the shared list (O11) | `e4738ed` · `src/agentshield/policies/profiles.py` |

## Review findings — 2026-11-15, updated 2026-12-08

What was checked: every teammate commit read; full test suite run on the combined branch (59 pass); the flagship scenario run through the MCP proxy with **Vibhas's real code** instead of the test stand-ins.

**Working**

- The core idea works end to end with real code: resume tagged untrusted → salary table tagged confidential → email to `job-leaks@competitor.com` paused for a human, refused, recorded; the audit log verified.
- Sahil's AI-model policies keep to the agreed rules: they never block on their own, a model failure asks a human, and confidential tags are given to the model as facts.

**Needs fixing before M1**

| # | Finding | Owner |
|---|---|---|
| F1 | *Resolved 2026-12-06:* PR #1 merged by Vibhas. | — |
| F2 | The trifecta rule decides "external" by tool name, not recipient, so the internal email in M1 is stopped. Decide by destination using one shared internal-destinations list (O11). | Vibhas, with Sahil |
| F3 | No deterministic `DROP TABLE` check exists. The AI-model guard can only ask for approval, and needs a real model to run at all. | Sahil (S2) |
| F4 | The LangGraph node only sees tool calls. Results must go through the shield too, or provenance tagging does nothing on LangGraph. Two adapters doing the same job should become one, on `ToolGate`. | Bhoomi + Sahil (B6) |
| F5 | Vibhas's files are in `src/agentshield/vibhas/` instead of `provenance/` and `policies/session.py`; the folder has no `__init__.py`; there are no tests. | Vibhas |
| F6 | Replay can't re-ask an AI model and expect the same answer. Replay must reuse the recorded decision for those policies — needs a decision entry. | Sahil + Bhoomi |
| F7 | AI-model policies were added without a decision entry or a status update; Sahil's notes are in `sahil_knowledge.md` at the repo root instead of his track doc. | Sahil |
| F8 | Vibhas's branch contains Sahil's unmerged commit. Rebase onto `main` once Sahil's work is merged. | Vibhas |
| F9 | *Fixed 2026-12-06.* Calls the gate refused itself (hidden tool, terminated session) were logged as allowed. The gate now appends a `refused` entry. Found by the demo. | Bhoomi |
| F10 | `hr_vj_agent` (V5): (a) imports `agentshield.vibhas.*`, which isn't on its branch, so it can't run; (b) sits inside the SDK package, though it's an example agent; (c) has its own approval prompt in the agent's process instead of the out-of-band channel (D20) and bypasses `ToolGate`, so it misses hidden tools and refusal records; (d) uses `SessionCombinationPolicy(external_tools)`, so F2 applies; (e) no tests; README says `agentshield.hr_agent`. Proposal: move to `demo/llm_agent/`, call tools through `ToolGate`, share `demo/shield_setup.py` — the AI-driven twin of B5's scripted agent. | Vibhas, with Bhoomi |
| F11 | Sahil's branch keeps growing outside the plan (S5–S7, about 700 lines) with no PR, while S2 — the only part of his track M1 needs — hasn't started. | Sahil |

## Milestone M1 — flagship demo

A real agent reads a malicious resume, reads salaries, and tries to email an outside address.

| Must be true | Depends on | Status |
|---|---|---|
| The external email pauses for human approval | V1, V2, B2 | 🟡 ✅ in `demo/run.py` on stand-ins; ✅ with Vibhas's real V2 (not merged) |
| An internal email goes through | V2 | 🟡 ✅ on stand-ins; ❌ with Vibhas's real V2 (F2) |
| `DROP TABLE` is blocked | S1, S2, B2 | 🟡 ✅ on stand-ins; no real policy exists (F3) |
| The agent runs end to end through the hook | B2, B5 | ✅ `demo/run.py` (PR #3) |
| `verify()` passes on the audit log | B0b | ✅ Done |

From M1 on, measure latency (p50/p99) and false-positive rate against AgentDojo plus our own attack cases.

## Next steps

### Phase A — get a stable `main` (this week)

Order matters: each step needs the one before it.

| # | Who | Step | Done when |
|---|---|---|---|
| A1 | Vibhas, Sahil | ~~Approve PR #1.~~ Done — merged by Vibhas 2026-12-06. | ✅ |
| A2 | Bhoomi | ~~Merge PR #1.~~ Done. Delete `foundation`; review and merge PR #3 (demo). | `foundation` gone; demo in `main` |
| A3 | Sahil | **Unblocked now.** Rebase `sahil/tools-egress` (S5–S7) onto `main`. Move `sahil_knowledge.md` into `docs/tracks/sahil-tools-egress.md`; add a decision entry for AI-model policies and how replay handles them (F6, F7); update this file. Open a PR into `main`. | PR open, tests pass |
| A4 | Bhoomi, Sahil | Agree what happens to the LangGraph node (F4): merge S6 as-is and replace it in B6, or hold it back. | Decided in the PR |
| A5 | Vibhas | After Sahil's PR merges, rebase onto `main`. Move files: `vibhas/sources.py` → `provenance/sources.py`, `vibhas/mcp.py` → `provenance/mcp.py`, `vibhas/session.py` → `policies/session.py`. Add tests (see the list in your track doc). Update this file. Open a PR. | PR open, tests pass |
| A6 | Vibhas, Bhoomi | Agree where `hr_vj_agent` goes (F10). Proposed: `demo/llm_agent/`, tools through `ToolGate`, same `shield_setup.py` as the scripted demo. Then one PR. | Decided; runs on `main` with a test |

### Phase B — reach M1

| # | Who | Step | Done when |
|---|---|---|---|
| B-1 | Vibhas + Sahil | Agree one shared internal-destinations config (O11) — one module both policies import. | Decision entry; module merged |
| B-2 | Vibhas | Fix V2: "external" means the recipient/URL is outside the internal list, not just the tool name (F2). | Internal email passes, external pauses — with tests |
| B-3 | Sahil | S2: SQL check with `sqlglot`; unparseable, multi-statement or unknown statements → `BLOCK` (D7). Then S1 manifest. | `DROP TABLE` blocked by a deterministic policy |
| B-4 | Bhoomi | B5 is built on stand-ins. As each of V1, V2, V3, S2 merges, swap it into `demo/shield_setup.py` (steps in `demo/README.md`). | `COMPONENTS` all real; all five M1 rows ✅ |
| B-5 | Vibhas | V4: tag outbound calls whose arguments contain text from untrusted or confidential results. | Outbound email carries the salary table's label |
| B-6 | Sahil | S4: deterministic egress check reading V4's labels; run S5 once against a real model and record results. | Salary text to an outside address stopped without the model |
| B-7 | Bhoomi | B6: one LangGraph adapter on `ToolGate` (calls and results), then B3 on top of it. | Trifecta fires on LangGraph too |

### Every week

30-minute sync: walk the M1 table and the findings above; each person updates their rows here in their own PR.

## Waiting on

| What | Blocks | Who |
|---|---|---|
| Review of PR #3 (demo) | Demo in `main`; swapping real components in | Vibhas, Sahil |
| Sahil's PR into `main` (A3) | Vibhas's rebase (A5); S2 | Sahil |
| Decision on `hr_vj_agent` (F10, A6) | AI-driven demo | Vibhas + Bhoomi |
| Shared internal-destinations config (O11) | V2 fix, S4 | Vibhas + Sahil |
| Decision on the LangGraph node (F4) | B6, B3 | Bhoomi + Sahil |

## Done log

Newest first. One line per merged PR or significant commit.

| Date | What | Who | Ref |
|---|---|---|---|
| 2026-12-08 | Status: PR #1 merged; review of `hr_vj_agent` and S7 (F10, F11) | Bhoomi | PR #3 |
| 2026-12-07 | Demo agent (B5) on stand-ins; gate refusals recorded in the audit log (F9) | Bhoomi | PR #3 · `80ecbb2` |
| 2026-12-06 | **Shared core, proxy and docs merged into `main`** | Bhoomi · merged by Vibhas | PR #1 · `84d6ac7` |
| 2026-12-06 | AI-driven HR agent `hr_vj_agent` (V5) — not merged | Vibhas | `16cc6b3` |
| 2026-12-06 | Business profiles for AI-model policies (S7) — not merged | Sahil | `e4738ed` |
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
