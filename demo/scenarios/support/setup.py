"""The support scenario's AgentShield configuration: which labelers and policies run.

It runs in-process (`AgentGuard`), so the customer's own message is screened too.
As teammates' work merges, swap the stand-in on each line for the real class and flip its
entry in COMPONENTS.
"""

from __future__ import annotations

from agentshield import Sensitivity, Trust
from agentshield.input import InputClassifierPolicy
from agentshield.vibhas.sources import SourceLabeler  # V1, real

from standins import (
    ArgumentLabeler,
    Destinations,
    PoisonedDescription,
    RefundGuard,
    Trifecta,
    UserInputLabeler,
    keyword_jailbreak_score,
)

U, T = Trust.UNTRUSTED, Trust.TRUSTED

SOURCES = {
    "lookup_order": (T, Sensitivity.INTERNAL),
    "lookup_customer": (T, Sensitivity.INTERNAL),  # refined per customer below
    "issue_refund": (T, Sensitivity.INTERNAL),
    "reply_to_customer": (T, Sensitivity.INTERNAL),
    "search_community": (U, Sensitivity.PUBLIC),  # anyone can post on the forum
}

# Each customer's record is labelled with *whose* it is, so a reply can carry the recipient's own data.
ARGUMENT_RULES = {"lookup_customer": ("customer_id", "customer", [("*", T, Sensitivity.CONFIDENTIAL)])}

DESTINATIONS = Destinations({"reply_to_customer": None})  # every reply leaves the company

# (task, what it does, real implementation merged?)
COMPONENTS = [
    ("V1", "tag tool results by source", True),
    ("B3", "screen the user's message (policy real; classifier model a stand-in)", True),
    ("B3 model", "jailbreak classifier model", False),
    ("V1+", "tag the user, and each customer's record, by who they are", False),
    ("V2", "lethal-trifecta rule, by destination and data subject", False),
    ("V3", "hide poisoned tool descriptions", False),
    ("S1", "refund rules", False),
]


def build():
    labelers = [
        SourceLabeler(SOURCES),  # V1 — Vibhas's real labeler
        UserInputLabeler(Trust.UNTRUSTED),  # V1+: the user is a customer, an outsider
        ArgumentLabeler(ARGUMENT_RULES),  # V1+
    ]
    policies = [
        InputClassifierPolicy(keyword_jailbreak_score, name="stand-in jailbreak classifier"),  # B3, real policy
        Trifecta(DESTINATIONS, data_subjects={"reply_to_customer": ("customer_id", "customer")}),  # V2
        PoisonedDescription(),  # V3
        RefundGuard(auto_limit=100.0),  # S1
    ]
    return policies, labelers
