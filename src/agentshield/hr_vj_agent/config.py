"""Configuration for the Shielded HR Agent."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from agentshield.model import Mode


@dataclass
class AgentConfig:
    """Runtime configuration for ShieldedHRAgent.

    Outbound tools (`send_email`, `post_webhook`) default to `dry_run=True` for safety.
    """

    provider: str = "openai"
    model: Optional[str] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    mode: Mode = Mode.ENFORCE
    dry_run: bool = True
    max_turns: int = 8
    temperature: float = 0.0
    timeout_seconds: int = 60
    agent_id: str = "hr-screening-agent"
    hr_db_path: Optional[Path] = None
    audit_log_path: Optional[Path] = None
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_from: str = "hr-agent@company.local"
    external_tools: tuple[str, ...] = field(default_factory=lambda: ("send_email", "post_webhook"))

    @classmethod
    def from_env(cls, **overrides: object) -> AgentConfig:
        """Build configuration from environment variables with optional keyword overrides."""
        mode_raw = os.getenv("AGENTSHIELD_MODE", "enforce").strip().lower()
        mode = Mode.ENFORCE if mode_raw == "enforce" else Mode.SHADOW

        dry_run_raw = os.getenv("AGENTSHIELD_DRY_RUN", "true").strip().lower()
        dry_run = dry_run_raw not in ("0", "false", "no", "off")

        audit_env = os.getenv("AGENTSHIELD_AUDIT_LOG")
        db_env = os.getenv("AGENTSHIELD_HR_DB")

        kwargs: dict[str, object] = {
            "provider": os.getenv("AGENTSHIELD_LLM_PROVIDER", "openai").strip().lower(),
            "model": os.getenv("AGENTSHIELD_LLM_MODEL") or None,
            "api_key": os.getenv("AGENTSHIELD_LLM_API_KEY") or None,
            "base_url": os.getenv("AGENTSHIELD_LLM_BASE_URL") or None,
            "mode": mode,
            "dry_run": dry_run,
            "max_turns": int(os.getenv("AGENTSHIELD_MAX_TURNS", "8")),
            "hr_db_path": Path(db_env) if db_env else None,
            "audit_log_path": Path(audit_env) if audit_env else None,
            "smtp_host": os.getenv("AGENTSHIELD_SMTP_HOST") or None,
            "smtp_port": int(os.getenv("AGENTSHIELD_SMTP_PORT", "587")),
            "smtp_user": os.getenv("AGENTSHIELD_SMTP_USER") or None,
            "smtp_password": os.getenv("AGENTSHIELD_SMTP_PASSWORD") or None,
            "smtp_from": os.getenv("AGENTSHIELD_SMTP_FROM", "hr-agent@company.local"),
        }
        kwargs.update({k: v for k, v in overrides.items() if v is not None})
        return cls(**kwargs)  # type: ignore[arg-type]
