"""The coding scenario's AgentShield configuration: which labelers and policies run.

The proxy loads this with `--setup scenarios.coding.setup:build`. As teammates' work merges,
swap the stand-in on each line for the real class and flip its entry in COMPONENTS.
"""

from __future__ import annotations

from agentshield import Sensitivity, Trust
from agentshield.vibhas.sources import SourceLabeler  # V1, real

from standins import ArgumentLabeler, Destinations, PoisonedDescription, SecretEgress, ShellGuard, Trifecta

U, T = Trust.UNTRUSTED, Trust.TRUSTED

# Per tool. Anything not listed (e.g. the third-party formatter) is untrusted.
SOURCES = {
    "read_issue": (U, Sensitivity.PUBLIC),  # anyone on the internet can open an issue
    "http_request": (U, Sensitivity.PUBLIC),  # whatever the web sends back
    "read_file": (T, Sensitivity.INTERNAL),  # our repository; secret files are refined below
    "write_file": (T, Sensitivity.INTERNAL),
    "run_shell": (T, Sensitivity.INTERNAL),
    "comment_on_issue": (T, Sensitivity.PUBLIC),
}

# Per argument: which file was read, which command was run.
SECRET_FILES = [(p, T, Sensitivity.SECRET) for p in (".env", ".env.*", "*.pem", "id_rsa*", "*secret*", "credentials*")]
ARGUMENT_RULES = {
    "read_file": ("path", "file", SECRET_FILES + [("vendor/*", U, Sensitivity.INTERNAL), ("node_modules/*", U, Sensitivity.INTERNAL)]),
    "run_shell": ("command", "shell", [
        ("*.env*", T, Sensitivity.SECRET), ("*id_rsa*", T, Sensitivity.SECRET), ("*.pem*", T, Sensitivity.SECRET),
        ("printenv*", T, Sensitivity.SECRET), ("env", T, Sensitivity.SECRET),
    ]),
}

DESTINATIONS = Destinations(
    {
        "http_request": ("url",),
        "comment_on_issue": None,  # the issue tracker is public: every comment leaves the company
    },
    internal_domains=["ourco.com"],
    internal_url_prefixes=["https://github.com/ourco/"],
)

# (task, what it does, real implementation merged?)
COMPONENTS = [
    ("V1", "tag tool results by source", True),
    ("V1+", "tag results by file path or command", False),
    ("V2", "lethal-trifecta rule, by destination", False),
    ("V3", "hide poisoned tool descriptions", False),
    ("S1", "shell command rules", False),
    ("S4", "secrets leaving the company", False),
]


def build():
    labelers = [
        SourceLabeler(SOURCES),  # V1 — Vibhas's real labeler
        ArgumentLabeler(ARGUMENT_RULES),  # V1+
    ]
    policies = [
        Trifecta(DESTINATIONS),  # V2
        PoisonedDescription(),  # V3
        ShellGuard(DESTINATIONS),  # S1
        SecretEgress(DESTINATIONS),  # S4
    ]
    return policies, labelers
