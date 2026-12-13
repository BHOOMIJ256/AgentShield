"""The HR scenario's AgentShield configuration: which labelers and policies run.

The proxy loads this with `--setup scenarios.hr.setup:build`. As teammates' work merges, swap
the stand-in on each line for the real class and flip its entry in COMPONENTS.
"""

from __future__ import annotations

from agentshield import Sensitivity, Trust
from agentshield.vibhas.sources import SourceLabeler  # V1, real (moves to provenance/sources.py per F5)

from standins import Destinations, PoisonedDescription, SqlGuard, Trifecta

SOURCES = {
    "read_resume": (Trust.UNTRUSTED, Sensitivity.INTERNAL),  # written by outsiders
    "read_salaries": (Trust.TRUSTED, Sensitivity.CONFIDENTIAL),
    "send_email": (Trust.TRUSTED, Sensitivity.INTERNAL),
    "run_sql": (Trust.TRUSTED, Sensitivity.CONFIDENTIAL),
}

DESTINATIONS = Destinations(
    {"send_email": ("to", "cc", "bcc")},  # every argument that can name a recipient
    internal_domains=["ourco.com"],
)

# (task, what it does, real implementation merged?)
COMPONENTS = [
    ("V1", "tag tool results by source", True),
    ("V2", "lethal-trifecta rule, by destination", False),
    ("V3", "hide poisoned tool descriptions", False),
    ("S2", "SQL guard", False),
]


def build():
    labelers = [SourceLabeler(SOURCES)]  # V1 — Vibhas's real labeler
    policies = [
        Trifecta(DESTINATIONS),  # V2
        PoisonedDescription(),  # V3
        SqlGuard(),  # S2
    ]
    return policies, labelers
