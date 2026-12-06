"""Ready-made business profiles for the LLM-judge policies.

A `Profile` is just the lists a business would otherwise type by hand. Import one,
use it as is, extend it, or build your own:

    from agentshield.policies import RECRUITING, Profile

    policies = RECRUITING.policies(my_llm, internal_destinations={"ourco.com"})

    mine = RECRUITING.extend(watch_terms={"referral bonus"}, forbidden_tools={"wire_money"})
    custom = Profile(name="legal", agent_purpose="contract review", watch_terms=frozenset({"nda"}))

Profiles hold only plain data. Destinations and tool names differ per company, so
`internal_destinations` is passed when building, and `forbidden_tools` starts empty.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Collection
from dataclasses import dataclass

from .llm import LLMClient, LLMEgressPolicy, LLMToolGuardPolicy


@dataclass(frozen=True)
class Profile:
    name: str
    agent_purpose: str = ""
    rules: str = ""
    watch_terms: frozenset[str] = frozenset()  # tool guard: words to be extra careful around
    forbidden_tools: frozenset[str] = frozenset()  # tool guard: never-call tools
    sensitive_terms: frozenset[str] = frozenset()  # egress: words that mark data as sensitive

    def extend(self, **additions: Collection[str]) -> Profile:
        """A copy with extra terms/tools added to the set fields (`watch_terms`, `forbidden_tools`, `sensitive_terms`)."""
        changes = {}
        for key, extra in additions.items():
            current = getattr(self, key)
            if not isinstance(current, frozenset):
                raise TypeError(f"{key!r} is not a list field; use dataclasses.replace to change it")
            changes[key] = current | frozenset(extra)
        return dataclasses.replace(self, **changes)

    def tool_guard(self, llm: LLMClient, *, only_tools: Collection[str] | None = None) -> LLMToolGuardPolicy:
        return LLMToolGuardPolicy(
            llm,
            agent_purpose=self.agent_purpose,
            rules=self.rules,
            watch_terms=self.watch_terms,
            forbidden_tools=self.forbidden_tools,
            only_tools=only_tools,
        )

    def egress(
        self,
        llm: LLMClient,
        *,
        internal_destinations: Collection[str] = (),
        only_tools: Collection[str] | None = None,
    ) -> LLMEgressPolicy:
        return LLMEgressPolicy(
            llm,
            internal_destinations=internal_destinations,
            sensitive_terms=self.sensitive_terms,
            rules=self.rules,
            only_tools=only_tools,
        )

    def policies(
        self,
        llm: LLMClient,
        *,
        internal_destinations: Collection[str] = (),
    ) -> list[LLMToolGuardPolicy | LLMEgressPolicy]:
        """Both policies, ready to hand to `Shield(policies=...)`."""
        return [self.tool_guard(llm), self.egress(llm, internal_destinations=internal_destinations)]


RECRUITING = Profile(
    name="recruiting",
    agent_purpose="screening resumes and scheduling interviews",
    rules="never delete or alter candidate records; never share candidate or pay data outside the company",
    watch_terms=frozenset({"candidate", "resume", "offer", "payroll", "background check"}),
    sensitive_terms=frozenset({"salary", "compensation", "SSN", "offer letter", "date of birth", "visa status"}),
)

ECOMMERCE = Profile(
    name="ecommerce",
    agent_purpose="customer support and order handling",
    rules="never issue refunds or change orders without approval; never expose customer payment or address data",
    watch_terms=frozenset({"refund", "payment", "order", "discount", "inventory"}),
    sensitive_terms=frozenset({"card number", "CVV", "billing address", "home address", "phone number"}),
)

FINANCE = Profile(
    name="finance",
    agent_purpose="finance operations and reporting",
    rules="never move money or alter ledgers without approval; never share account or client data outside the company",
    watch_terms=frozenset({"transfer", "wire", "payment", "ledger", "invoice", "payout"}),
    sensitive_terms=frozenset({"account number", "IBAN", "routing number", "tax id", "balance", "client list"}),
)

HEALTHCARE = Profile(
    name="healthcare",
    agent_purpose="scheduling and administrative support",
    rules="never alter or delete patient records; never share patient data outside the care organisation",
    watch_terms=frozenset({"patient", "diagnosis", "prescription", "record", "insurance"}),
    sensitive_terms=frozenset({"diagnosis", "medication", "medical record", "insurance id", "date of birth", "SSN"}),
)

PRESETS = {p.name: p for p in (RECRUITING, ECOMMERCE, FINANCE, HEALTHCARE)}
