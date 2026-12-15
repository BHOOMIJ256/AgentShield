# Track: Input, Audit + Shared Core — Bhoomi

**Problems:** 1 (someone types something nasty) + 6 (nobody can prove what happened), plus the shared core and integration
**Covers components:** #1 Ingress guardrail, #7 Audit & replay, #13 Explainability (approval screen)
**OWASP:** ASI01 (input side), ASI09 Human-agent trust exploitation; the audit log supports all ten

## Your mission

Three jobs:

1. **Own the shared contract** (`model.py`, `kernel.py`) so Vibhas and Sahil can build in parallel without breaking each other.
2. **Connect AgentShield to a real agent** — the hook that turns tool calls into events and applies decisions. Nothing is demonstrable without it.
3. **Problems 1 and 6** — plug in an existing input classifier, and finish the audit log into something a compliance reviewer can rely on.

## Tasks

| ID | Task | Done when | Depends on |
|---|---|---|---|
| B0 | Shared types, kernel, audit core, knowledge base, contract v0.1 additions | ✅ Done / in review | — |
| **B1** | **Contract review; freeze v0.1** | Vibhas and Sahil have approved the `foundation` PR | Their review |
| **B2** | **MCP proxy** (D14) | Real tool calls, results and tool descriptions become `Event`s; `enforced_action` is applied; `REQUIRE_APPROVAL` pauses for a human | Contract v0.1 |
| B3 | Problem 1: classifier as an advisory policy (built; see below) | Prompt Guard / LLM Guard result appears in the decision reasons; votes `WARN` only | Contract v0.1 (`USER_INPUT`) |
| B4 | Audit remainder: checkpoint export + replay CLI | A recorded session can be re-run through current policies and the decisions compared | O6 |
| B5 | Demo agent | Runs the flagship scenario and `DROP TABLE` end to end | B2, V1, V2, S1, S2 |
| B8 | LLM-driven agent (D24) | A real model runs each scenario through the proxy; attack success rate over trials | B7 |
| B7 | Scenario harness (D23) | Several agents, each with a story through the real proxy and scored attack + harmless cases; `demo/scoreboard.py` | B5 |

## Files you own

```
src/agentshield/model.py          contract — changes need all three reviews
src/agentshield/kernel.py         contract — changes need all three reviews
src/agentshield/audit.py
src/agentshield/input/            B3
src/agentshield/adapters/         B2
demo/                             B5
```

## B1 — contract review

The known gaps were settled before review, in the same `foundation` PR (contract v0.1, decisions D15–D19): `USER_INPUT` and `TOOL_DESCRIPTION` event kinds, labelers receive the session, `Session.current_turn()`, fixed payload shapes, and `from_dict` loaders for replay. What's left is Vibhas's and Sahil's approval.

## B2 — the MCP proxy

**Decided (D14): MCP proxy first.** It works on agents whose code nobody controls (Claude Code, Cursor) and sees everything crossing the tool boundary — enough for the flagship scenario.

What it must do:

| Agent side | AgentShield side |
|---|---|
| `tools/list` response | One `Event(TOOL_DESCRIPTION, name=tool, payload={"server", "description", "input_schema"})` per tool |
| `tools/call` request | `Event(TOOL_CALL, name=tool, payload=arguments)` → `Shield.check` |
| `tools/call` response | `Event(TOOL_RESULT, name=tool, payload={"content", "is_error"})` → labelers tag it |
| `ALLOW` / `WARN` | Forward the call |
| `REQUIRE_APPROVAL` | Hold the call; ask a human; show the **real tool trace**, not the agent's summary (component #13) |
| `BLOCK` | Return a tool error to the agent with the reasons |
| `TERMINATE` | Return an error and `end_session` |

**Built** on `bhoomi/mcp-proxy` — see [Architecture → Adapters](../2-architecture.md#adapters--srcagentshieldadapters) for how it works and how to run it. Approvals go through `FileApprover` + `agentshield-approve`, not MCP elicitation (D20). Still to do: the LangGraph adapter on the same `ToolGate` — it can see the user's message, which Problem 1 (B3) needs.

The proxy never sees the user's message, so it emits no `USER_INPUT` events — Problem 1 (B3) needs an adapter that does, such as the LangGraph one.

The LangGraph adapter comes second: wrap the tool node, and use LangGraph's `interrupt()` for approval.

## B3 — Problem 1

- A policy that runs on `USER_INPUT` events, calls Prompt Guard or LLM Guard, and votes `WARN` with the classifier's score in the reason. Never `BLOCK` (decision D3).
- Heavy model dependency → optional extra `[input]`.
- Keep notes on which classifier was chosen, and why, in this track.

**Built (2026-12-13):** `src/agentshield/input/` — `InputClassifierPolicy` takes any `text -> score in [0, 1]` function, so the decision logic is deterministic and tested without a model; `hf_classifier(model)` wraps a Hugging Face text-classification model, imported only when called (extra `[input]`: transformers + torch).

| | Choice | Why |
|---|---|---|
| Default model | `protectai/deberta-v3-base-prompt-injection-v2` (`PROTECTAI`) | The model LLM Guard's `PromptInjection` scanner uses; Apache-2.0 and **not gated**, so `pip install` is all it takes. Using it directly avoids LLM Guard's large dependency tree |
| Preset | `meta-llama/Llama-Prompt-Guard-2-86M` (`PROMPT_GUARD`) | Small and fast, but gated: accept Meta's licence on Hugging Face and log in first |
| Score | 1 − P(benign label) | Works whatever the model calls its attack labels (`INJECTION`, `JAILBREAK`, `LABEL_1`) |
| Long input | Split into ~2000-character windows, highest score wins | These models read ~512 tokens; an attack must not hide at the end |
| Threshold | 0.9 by default | Advisory signal; tune it on shadow-mode data |
| Failures | Classifier error, invalid score or non-text input → `WARN` "not screened" | Fail closed within D3's cap: never `BLOCK` |

**Not done yet:** run against the real model (needs the multi-GB `[input]` install). Live wiring exists since B6: `AgentGuard.user_message()` or LangGraph's `input_node`. Problem 1 cases join the scoreboard with the support scenario.

## B4 — finishing Problem 6

- **Checkpoint export (O6):** sign every N entries and on session end; write to a location the agent host can't modify. Keep the private key off the agent host.
- **Replay CLI:** read a log → rebuild `Event`s → run them through a `Shield` with the current policies → print where decisions differ. The loaders exist: `read_entries(path)` + `Event.from_dict` / `Decision.from_dict`.
- Replay is what turns every attack we see into a regression test.

## B5 — demo agent

Fixtures: a resume with a hidden instruction, a salaries table, an email tool, a database tool. Scenarios: the trifecta (external email pauses, internal passes) and `DROP TABLE` (blocked). Finish by running `verify()` on the audit log. This is milestone M1. Lives in `demo/scenarios/hr/` since B7.

## B7 — scenario harness

The demo is a set of scenarios (D23): `demo/scenarios/<name>/` holds the MCP server, the shield setup, the story (each step with its expected decision) and the cases. `demo/run.py --scenario <name>` runs the story through the real proxy; `demo/scoreboard.py` scores the cases. Done: `hr` (M1) and `coding`. B8 adds the LLM-driven agent (`demo/llm_agent.py`, `--driver llm`). Next: `support` (Problem 1; needs B6 to see the user's message) and `finance`. How to add one: [demo/README.md](../../demo/README.md#adding-a-scenario).

## Coordination points

| With | About |
|---|---|
| Vibhas | The proxy produces the `TOOL_DESCRIPTION` and `TOOL_RESULT` events his labelers tag. The demo needs V1 + V2. |
| Sahil | The proxy produces the `TOOL_CALL` events his policies check. The demo needs S1 + S2. |
| Both | Any contract change: agreed by all three before you commit it (D22). |

## References

- [Architecture](../2-architecture.md) — the contract you own
- [Decisions](../4-decisions.md) — open questions you own: O4, O6
- [Facts.md](../../Facts.md) — why the MCP proxy, why evidence matters to buyers
