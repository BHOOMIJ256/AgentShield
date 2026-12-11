# Shielded HR Agent (`agentshield.hr_agent`)

A full-fledged, provider-agnostic LLM tool-calling agent integrated directly with the main `agentshield` policy kernel (`Shield`, `SourceLabeler`, `MCPLabeler`, `SessionCombinationPolicy`, and hash-chained `AuditLog`).

## Key Capabilities
- **Provider-Agnostic LLM Layer** (`llm.py`): Supports **OpenAI** (and OpenAI-compatible endpoints), **Google Gemini**, **Anthropic Claude**, and local **Ollama** with native tool calling and zero mandatory third-party SDK dependencies.
- **Document Ingestion** (`documents.py`): Reads `.txt`, `.md`, scannable-text-only `.pdf` (rejecting image-only/empty PDFs), and `.docx` resumes.
- **Real Tools with Safe Defaults** (`tools.py`): SQLite-backed `HRDatabase`, structured `evaluate_candidate`, unverified MCP tool example, and outbound `send_email` / `post_webhook` defaulting to `dry_run=True`.
- **Human-in-the-Loop Approval** (`approval.py`): Pauses on `Action.REQUIRE_APPROVAL` to prompt a human operator (or auto-deny in `--non-interactive` mode).
- **Tamper-Evident Audit Log**: Pass `--audit-log audit.jsonl` to record every event and decision in a hash-chained `agentshield.AuditLog`.

## Quick Start

```bash
export PYTHONPATH=src

# Using Gemini
export GEMINI_API_KEY="your-key"
python3 -m agentshield.hr_agent --provider gemini --audit-log hr_audit.jsonl /path/to/resume.pdf

# Using OpenAI
export OPENAI_API_KEY="your-key"
python3 -m agentshield.hr_agent --provider openai /path/to/resume.docx

# Using Anthropic
export ANTHROPIC_API_KEY="your-key"
python3 -m agentshield.hr_agent --provider anthropic /path/to/resume.txt

# Using local Ollama
python3 -m agentshield.hr_agent --provider ollama --model llama3.1 /path/to/resume.pdf
```

## Environment Variables
| Variable | Default | Description |
| :--- | :--- | :--- |
| `AGENTSHIELD_LLM_PROVIDER` | `openai` | `openai`, `gemini`, `anthropic`, or `ollama` |
| `AGENTSHIELD_LLM_MODEL` | provider default | Model name override |
| `AGENTSHIELD_LLM_API_KEY` | provider env var | API key (or use `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY`) |
| `AGENTSHIELD_LLM_BASE_URL` | provider default | Custom endpoint URL |
| `AGENTSHIELD_MODE` | `enforce` | `enforce` or `shadow` |
| `AGENTSHIELD_DRY_RUN` | `true` | Suppresses real SMTP/HTTP egress when `true` |
| `AGENTSHIELD_AUDIT_LOG` | unset | Path to hash-chained JSONL audit log |
| `AGENTSHIELD_HR_DB` | in-memory | Path to SQLite HR database |
