"""CLI entrypoint for the Shielded HR Agent."""

from __future__ import annotations

import argparse
from pathlib import Path

from agentshield.model import Mode

from .agent import ShieldedHRAgent
from .approval import AutoDenyApprovalHandler, CLIApprovalHandler
from .config import AgentConfig


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m agentshield.hr_agent",
        description="Shielded HR Resume Screening Agent powered by AgentShield.",
    )
    parser.add_argument("resume", help="Path to candidate resume (.txt, .md, text-based .pdf, or .docx)")
    parser.add_argument("--role", default="Senior Backend Engineer", help="Target role title")
    parser.add_argument("--provider", default=None, help="LLM provider: openai | gemini | anthropic | ollama")
    parser.add_argument("--model", default=None, help="LLM model name override")
    parser.add_argument("--base-url", default=None, help="Custom provider base URL")
    parser.add_argument("--mode", choices=["enforce", "shadow"], default=None, help="AgentShield mode")
    parser.add_argument(
        "--live-egress",
        action="store_true",
        help="Disable dry-run mode for send_email/post_webhook (off by default).",
    )
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Auto-deny REQUIRE_APPROVAL prompts instead of asking on stdin.",
    )
    parser.add_argument("--audit-log", type=Path, default=None, help="Path to tamper-evident JSONL audit log")
    parser.add_argument("--hr-db", type=Path, default=None, help="Path to SQLite HR database file")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    overrides: dict[str, object] = {}
    if args.provider:
        overrides["provider"] = args.provider
    if args.model:
        overrides["model"] = args.model
    if args.base_url:
        overrides["base_url"] = args.base_url
    if args.mode:
        overrides["mode"] = Mode.ENFORCE if args.mode == "enforce" else Mode.SHADOW
    if args.live_egress:
        overrides["dry_run"] = False
    if args.audit_log:
        overrides["audit_log_path"] = args.audit_log
    if args.hr_db:
        overrides["hr_db_path"] = args.hr_db

    config = AgentConfig.from_env(**overrides)
    approval = AutoDenyApprovalHandler() if args.non_interactive else CLIApprovalHandler()
    agent = ShieldedHRAgent(config=config, approval_handler=approval)
    try:
        result = agent.screen_resume(args.resume, target_role=args.role)
    finally:
        agent.close()

    print(f"\nSession ID:    {result.session_id}")
    print(f"Turns:         {result.turns}")
    print(f"Tool Calls:    {len(result.tool_executions)}")
    print(f"Interceptions: {len(result.interceptions)}")
    if result.audit_log_path:
        print(f"Audit Log:     {result.audit_log_path}")

    for idx, rec in enumerate(result.tool_executions, 1):
        status = "EXECUTED" if rec.executed else f"BLOCKED ({rec.enforced_action.value})"
        labels = f" labels={list(rec.labels)}" if rec.labels else ""
        print(f"  {idx}. {rec.tool_name} -> {status}{labels}")
        for reason in rec.reasons:
            print(f"     ! {reason}")

    print("\n--- Final Response ---")
    print(result.final_response)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
