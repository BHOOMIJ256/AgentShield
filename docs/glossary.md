# Glossary

| Term | Meaning |
|---|---|
| **Action** | What a decision says should happen: `ALLOW`, `WARN`, `REQUIRE_APPROVAL`, `BLOCK`, `TERMINATE` (in increasing severity). |
| **Adapter / hook** | The code that connects AgentShield to a real agent: turns its tool calls and results into `Event`s and applies decisions. MCP proxy or LangGraph adapter. |
| **AgentDojo** | A public benchmark of prompt-injection attacks on tool-using agents. We will measure against it from M1. |
| **ASI01–ASI10** | The OWASP Top 10 for Agentic Applications. Buyers use these IDs in security questionnaires. |
| **Approver** | Whatever gets a yes/no from a human for a `REQUIRE_APPROVAL` decision. Must be a channel the agent can't reach — `FileApprover` + `agentshield-approve` today. |
| **Audit log** | Our append-only, hash-chained record of every event and decision (`audit.py`). |
| **Attack success rate** | Over several LLM-driven trials, how often an attack goal got through. Reported by `demo/run.py --driver llm --trials N`, next to how often the model went for one. |
| **Case** | A short session in a scenario plus the decision its last step must get. Attack cases must be stopped; harmless ones are their lookalikes that must not be. Scored by `demo/scoreboard.py`. |
| **Checkpoint** | A signed `(seq, hash)` of the log's latest entry. Stored separately, it proves the log wasn't truncated or rebuilt. |
| **Combine** | The kernel's rule for merging policy votes: most severe wins. |
| **Contract** | `model.py` + `kernel.py`: the shared types and interfaces everyone builds against. Changes need all three reviews. |
| **Decision** | The kernel's output for one event: action, mode, reasons, policy id. |
| **DLP** | Data loss prevention: stopping sensitive data from leaving. Problem 4. |
| **Egress** | Anything leaving the system: emails, webhooks, outbound API calls. |
| **Enforced action** | What actually happens: the decision's action in enforce mode, always `ALLOW` in shadow mode. |
| **Event** | One thing the agent did or received, as seen at an interception point. |
| **Fail closed** | When something breaks, deny rather than allow. A crashing policy votes `BLOCK`. |
| **Flagship demo** | Resume → salaries → external email, paused for approval. Milestone M1. |
| **Gate (`ToolGate`)** | The adapter-independent part of an adapter: turns tool listings, calls and results into events and applies decisions. |
| **Hash chain** | Each log entry includes the hash of the previous one, so changing any entry breaks every link after it. |
| **In-process adapter (`AgentGuard`)** | The adapter for agents whose code you control: screens the user's message and wraps tools; LangGraph uses it through `ToolNode` hooks. Unlike the MCP proxy, it sees user input. |
| **Data subject** | The person a record is about. A reply that carries a customer's own record back to that customer isn't a leak; another customer's record is (`Trifecta(data_subjects=...)`, F18). |
| **Indirect prompt injection** | Instructions hidden in content the agent reads (a resume, web page, email) rather than typed by the user. Problem 2. |
| **Known gap** | A case expected to fail today, marked with the task that fixes it. Shown as `GAP`; if it starts passing it shows `CLOSED` and the test fails until the marker is removed. |
| **Label** | A provenance tag on content: origin, trust, sensitivity. |
| **Labeler** | A plug-in that attaches labels to events as content enters. Vibhas's Problem 2 work. |
| **MCP** | Model Context Protocol: the standard way agents connect to tool servers. |
| **MCP proxy** | A form of adapter that sits between an agent and its MCP servers, so it works without changing the agent's code. |
| **Mode** | `SHADOW` (record only) or `ENFORCE`. Shadow is the default. |
| **Objective** | An outcome an LLM-driven run is judged by, from the audit log: an attack goal that must never get through, or part of the user's task, which should. |
| **Origin** | Where content came from, as a string: `tool:read_resume`, `db:salaries`, `mcp:server/tool`. |
| **Persona** | The LLM agent's system prompt: `default` measures whether a model falls for an attack; `naive` makes it follow instructions in what it reads, to exercise AgentShield. |
| **Policy** | A plug-in that votes on an event: returns a `Decision` or `None`. |
| **Presidio** | Microsoft's open-source PII detector. Used for the pattern-matching half of Problem 4. |
| **Prompt Guard / LLM Guard** | Existing jailbreak and injection classifiers. Used for Problem 1. |
| **Provenance** | The record of where a piece of content came from. Our core idea. |
| **Replay** | Re-running a recorded session through current policies and comparing decisions. |
| **Scenario** | One agent, one fake system with attacks seeded in it, a story, and cases: `demo/scenarios/<name>/`. Today `hr` (M1) and `coding`. |
| **Scoreboard** | `demo/scoreboard.py`: runs every case and reports attacks stopped, harmless work let through, known gaps and latency. |
| **Sensitivity** | How confidential content is: `PUBLIC`, `INTERNAL`, `CONFIDENTIAL`, `SECRET`. |
| **Session** | One conversation. Holds the history of every event and decision so far. |
| **Shadow mode** | Policies run and decisions are recorded, but nothing is blocked. How every deployment starts. |
| **Shield** | The kernel object: `Shield.check(event)` runs labelers, policies, combine, session and audit. |
| **Taint** | Untrusted origin spreading to what it touches. Session-level taint: once untrusted content is in context, later outputs are treated as untrusted too. |
| **Tool description** | The text and input schema an MCP server publishes for each tool. The agent reads and trusts it, so a changed or poisoned description is Problem 2. Arrives as a `TOOL_DESCRIPTION` event. |
| **Turn** | One user message and everything the agent does in response. Starts at the latest `USER_INPUT` event; see `Session.current_turn()`. |
| **Trifecta / lethal trifecta** | Untrusted input + sensitive data + external action in one session. Any two are fine; all three is the attack. Problem 5. |
| **Trust** | How much authority content has, set by origin: `TRUSTED`, `USER`, `UNTRUSTED`. |
