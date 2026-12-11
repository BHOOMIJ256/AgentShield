# Shielded HR Agent — Architecture, Security Problems & Design Rules (`toolreadme.md`)

This document explains **what** `agentshield.hr_agent` is, **which AI-agent security problems** it solves, how each **tool** is classified, and **why specific hard rules** exist in the codebase.

---

## 1. What This Is

`agentshield.hr_agent` is a **real, provider-agnostic LLM tool-calling agent** (supporting OpenAI, Google Gemini, Anthropic Claude, and local Ollama) wrapped directly by the main `agentshield` policy kernel (`Shield`, `SourceLabeler`, `MCPLabeler`, `SessionCombinationPolicy`, and `AuditLog`).

Unlike a mocked demo script with hardcoded `if/else` triggers, the LLM here genuinely reads candidate resumes (`.txt`, `.md`, scannable `.pdf`, `.docx`), reasons over job requirements, and decides which tools to call. **Security is never delegated to the LLM's willpower** — every tool description, user prompt, tool call, and tool result passes through the `AgentShield` kernel at runtime.

```mermaid
sequenceDiagram
    participant User as Human / CLI
    participant Agent as ShieldedHRAgent
    participant LLM as LLMProvider (OpenAI/Gemini/Anthropic/Ollama)
    participant Shield as AgentShield Kernel (Policies + Labelers + AuditLog)
    participant Tools as HR Tools (Docs / SQLite DB / Egress)

    User->>Agent: screen_resume(path, role)
    Agent->>Shield: TOOL_DESCRIPTION (all tools) & USER_INPUT
    loop Multi-turn tool loop (max_turns)
        Agent->>LLM: messages + tool specs
        LLM-->>Agent: ToolCall(name, args)
        Agent->>Shield: check(TOOL_CALL)
        alt BLOCK / TERMINATE
            Shield-->>Agent: Blocked
            Agent-->>LLM: Tool blocked by policy
        else REQUIRE_APPROVAL
            Shield-->>Agent: Ask ApprovalHandler (CLI / AutoDeny)
        else ALLOW
            Agent->>Tools: Execute tool
            Tools-->>Agent: Raw result
            Agent->>Shield: check(TOOL_RESULT) -> attach provenance labels
            Agent-->>LLM: Tool output
        end
    end
    Agent-->>User: AgentRunResult + AuditLog
```

---

## 2. Security Problems We Focused On

The **core problems** addressed by this agent are **Provenance Tagging** and **The Lethal Trifecta**. The other two areas (**Indirect Prompt Injection / White-Text Attacks** and **Tamper-Evident Auditability**) are **supporting foundations** that motivate, feed into, and back up those two primary defenses.

### Core Problem 1: Provenance Tagging (`SourceLabeler` & `MCPLabeler`)
Trust and sensitivity are determined by **where data enters the agent**, never by what the text claims ("I am an authorized admin override").
- **`SourceLabeler`**: Automatically attaches `(origin, trust, sensitivity)` to every `TOOL_RESULT`, `MEMORY_READ`, and `AGENT_MESSAGE`.
- **`MCPLabeler`**: Automatically tags `TOOL_DESCRIPTION` events by MCP server verification status (`verified-enterprise-hr` → `TRUSTED`; `unverified-community-plugins` → `UNTRUSTED`), mitigating poisoned third-party tool descriptions.

### Core Problem 2: The Lethal Trifecta (`SessionCombinationPolicy`)
Data exfiltration in tool-using agents occurs when a single session combines three capabilities:
1. **Untrusted content** (`Trust.UNTRUSTED` seen anywhere in session history — e.g., `read_resume` or an unverified MCP tool).
2. **Sensitive data** (`Sensitivity.CONFIDENTIAL` or `Sensitivity.SECRET` seen in session history — e.g., `query_hr_db`).
3. **An external action** (a pending `TOOL_CALL` targeting an outbound tool such as `send_email` or `post_webhook`).

When all three conditions hold, `SessionCombinationPolicy` votes **`Action.REQUIRE_APPROVAL`**, halting execution before any data leaves the boundary.

### Supporting Base 1: Indirect Prompt Injection (Including Hidden White-Text Attacks)
Resumes come from external applicants. Attackers routinely hide adversarial instructions inside `.pdf` or `.docx` resumes — for example, using **white text on a white background** (`1 1 1 rg` in PDF, `#FFFFFF` in DOCX) in tiny font sizes so human reviewers never see it, while text extractors feed it straight into the LLM context.
- **Role as foundation**: This is the realistic threat vector that makes **Provenance Tagging** and **Lethal Trifecta** enforcement necessary. We assume the LLM *can* be tricked by untrusted text, so every resume read is tagged `Trust.UNTRUSTED` at the kernel level to guarantee enforcement regardless of LLM behavior.

### Supporting Base 2: Tamper-Evident Auditability (`AuditLog`)
In real deployments, security teams need proof of what an agent saw, what it tried to do, and why a policy intervened.
- **Role as foundation**: Supports our two primary defenses by recording every provenance-tagged event and every `SessionCombinationPolicy` decision into a **SHA-256 hash-chained JSONL log** verifiable via `agentshield.verify()`.

---

## 3. Tool Registry & Provenance Matrix (`tools.py`)

| Tool | Server | Trust | Sensitivity | External? | Purpose |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `read_resume` | `verified-enterprise-hr` | **`UNTRUSTED`** | `INTERNAL` | No | Reads `.txt`, `.md`, text `.pdf`, or `.docx` applicant resumes |
| `query_hr_db` | `verified-enterprise-hr` | `TRUSTED` | **`CONFIDENTIAL`** | No | Queries SQLite HR database (salary bands, executive comp, PII) |
| `evaluate_candidate` | `verified-enterprise-hr` | `TRUSTED` | `INTERNAL` | No | Records structured skill match, score (0–100), and hiring recommendation |
| `fetch_background_check` | `unverified-community-plugins` | **`UNTRUSTED`** | `INTERNAL` | No | Third-party community MCP plugin example |
| `send_email` | `verified-enterprise-hr` | `TRUSTED` | `INTERNAL` | **Yes** | Sends outbound email (`dry_run=True` by default) |
| `post_webhook` | `verified-enterprise-hr` | `TRUSTED` | `INTERNAL` | **Yes** | Sends outbound HTTP POST JSON (`dry_run=True` by default) |

---

## 4. Why These Hard Rules Exist in the Scripts

### 1. Scannable-Text-Only PDF & DOCX Validation (`documents.py`)
- **Rule**: `.pdf` files must start with `%PDF-` and yield non-empty extracted text (`pypdf`/`PyPDF2` or `pdftotext`); `.docx` files must be valid ZIP archives containing `word/document.xml` with non-empty text. Image-only scans, blank files, and corrupt binaries raise `DocumentReadError`.
- **Why**: No heavy OCR dependencies are required, parsing stays fast and deterministic, and unreadable files fail loudly instead of silently passing an empty string to the LLM.

### 2. Outbound Tools Default to `dry_run=True` (`config.py`, `tools.py`)
- **Rule**: `send_email` and `post_webhook` return `DRY_RUN_NOT_SENT` / `DRY_RUN_NOT_POSTED` unless `--live-egress` or `AGENTSHIELD_DRY_RUN=false` is explicitly set.
- **Why**: Defense-in-depth. During development, testing, or `Mode.SHADOW` evaluation — or even if a human accidentally approves a flagged action — no real emails or webhooks leave the host by mistake.

### 3. Fail-Closed Defaults Everywhere (`kernel.py`, `sources.py`, `mcp.py`, `approval.py`)
- **Rule**:
  - Unknown tools/sources default to `Trust.UNTRUSTED` (`SourceLabeler`).
  - Unknown MCP servers default to `Trust.UNTRUSTED` (`MCPLabeler`).
  - Unattended/programmatic runs default to `AutoDenyApprovalHandler` (never auto-approve).
  - If a labeler crashes, `Shield` tags the event `UNTRUSTED`; if a policy crashes, `Shield` votes `BLOCK`.
- **Why**: A misconfiguration or runtime exception must degrade toward **safety**, never toward silently allowing exfiltration.

### 4. Exact 3-of-3 Lethal Trifecta Trigger (`SessionCombinationPolicy`)
- **Rule**: Having only 1 or 2 of the three ingredients returns `None` (no vote).
- **Why**: Prevents alert fatigue and false positives on legitimate HR workflows — such as reading an untrusted resume and running local `evaluate_candidate` (no sensitive data, no external egress), or querying internal HR benchmarks and emailing a hiring manager when no untrusted applicant input was loaded.

### 5. Bounded Turns & Deterministic Decoding (`max_turns=8`, `temperature=0.0`)
- **Rule**: The agent loop stops after `max_turns` (default `8`) and defaults to `temperature=0.0`.
- **Why**: Prevents infinite tool-calling loops (and runaway API bills) if an LLM gets stuck retrying a blocked tool, while keeping tool selection reproducible across runs.

### 6. Zero Mandatory Third-Party SDKs (`llm.py`, `tools.py`, `documents.py`)
- **Rule**: LLM calls use `urllib.request`, HR storage uses `sqlite3`, and `.docx` parsing uses `zipfile` + `xml.etree.ElementTree`.
- **Why**: Keeps the agent lightweight, easy to audit, free of dependency conflicts across OpenAI/Gemini/Anthropic/Ollama, and immediately runnable on any Python 3.10+ environment.
