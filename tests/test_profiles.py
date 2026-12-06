import pytest

from agentshield import Action, Event, EventKind, Session
from agentshield.policies import ECOMMERCE, PRESETS, RECRUITING, LLMEgressPolicy, LLMToolGuardPolicy, Profile


def llm(system, user):
    return '{"risk":"none"}'


def test_policies_builds_both_classes_from_one_profile():
    guard, egress = RECRUITING.policies(llm, internal_destinations={"ourco.com"})
    assert isinstance(guard, LLMToolGuardPolicy) and isinstance(egress, LLMEgressPolicy)
    assert "payroll" in guard.system_prompt and "HR" not in guard.system_prompt  # purpose text, not a brand
    assert "salary" in egress.system_prompt and "ourco.com" in egress.system_prompt


def test_each_preset_changes_the_prompt():
    assert "refund" in ECOMMERCE.tool_guard(llm).system_prompt
    assert "refund" not in RECRUITING.tool_guard(llm).system_prompt
    assert set(PRESETS) == {"recruiting", "ecommerce", "finance", "healthcare"}


def test_extend_adds_without_changing_the_original():
    mine = RECRUITING.extend(watch_terms={"referral bonus"}, forbidden_tools={"wire_money"})
    assert "referral bonus" in mine.watch_terms and "candidate" in mine.watch_terms
    assert "referral bonus" not in RECRUITING.watch_terms
    d = mine.tool_guard(llm).evaluate(Event(EventKind.TOOL_CALL, "s", "a", "wire_money", {}), Session("s"))
    assert d.action is Action.REQUIRE_APPROVAL  # forbidden tool carried through the profile


def test_extend_rejects_non_list_fields():
    with pytest.raises(TypeError):
        RECRUITING.extend(rules={"x"})


def test_custom_profile_and_empty_profile_work():
    legal = Profile(name="legal", agent_purpose="contract review", watch_terms=frozenset({"nda"}))
    assert "nda" in legal.tool_guard(llm).system_prompt
    assert "Example:" in Profile(name="blank").egress(llm).system_prompt  # generic prompt still complete
