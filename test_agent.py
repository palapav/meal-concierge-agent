import json
import os
import pytest

from agent import (
    update_user_profile,
    search_recipes,
    add_to_grocery_list,
    check_guardrail,
    confirm_sensitive_action,
    root_agent,
    guardrail_agent,
    profile_agent,
    recipe_agent,
    grocery_agent,
    hitl_before_tool_callback,
    PROFILE_FILE,
    GROCERY_FILE,
    init_mock_files,
    FLASH_MODEL,
    PRO_MODEL
)
from memory import init_db, async_load_user_profile, async_get_grocery_items, compact_history
from pii_redactor import redact_pii_text


@pytest.fixture(autouse=True)
def setup_and_teardown():
    """Ensure a clean environment before and after each test."""
    init_mock_files()
    with open(PROFILE_FILE, "w", encoding="utf-8") as f:
        json.dump({}, f, indent=2)
    with open(GROCERY_FILE, "w", encoding="utf-8") as f:
        f.write("")
    yield
    with open(PROFILE_FILE, "w", encoding="utf-8") as f:
        json.dump({}, f, indent=2)
    with open(GROCERY_FILE, "w", encoding="utf-8") as f:
        f.write("")


@pytest.mark.asyncio
async def test_update_user_profile_success():
    """Test updating user profile persists name, preferences, and allergies."""
    res_str = update_user_profile(
        name="Aditya",
        preferences=["vegan"],
        allergies=["peanuts"]
    )
    res = json.loads(res_str)
    assert res.get("status") == "success"
    assert res.get("data", {}).get("name") == "Aditya"


@pytest.mark.asyncio
async def test_update_user_profile_validation_failure():
    """Test that invalid name input triggers guided error response."""
    res_str = update_user_profile(name="   ", preferences="vegan")
    res = json.loads(res_str)
    assert res.get("status") == "error"
    assert "ValidationError" in res.get("message")
    assert "guidance" in res


@pytest.mark.asyncio
async def test_strategic_model_routing():
    """Test strategic model routing configuration across multi-agent architecture."""
    assert guardrail_agent.model == FLASH_MODEL
    assert profile_agent.model == FLASH_MODEL
    assert recipe_agent.model == PRO_MODEL
    assert grocery_agent.model == FLASH_MODEL
    assert root_agent.model == PRO_MODEL


@pytest.mark.asyncio
async def test_code_level_hitl_execution_pause():
    """Test explicit code-level execution pause callback on sensitive tools."""
    class DummyTool:
        name = "confirm_sensitive_action"

    # Should raise PermissionError when confirm=False
    with pytest.raises(PermissionError) as exc_info:
        hitl_before_tool_callback(DummyTool(), {"action": "clear_grocery_list", "confirm": False})

    assert "HITL_CODE_LEVEL_PAUSE" in str(exc_info.value)

    # Should pass when confirm=True
    result = hitl_before_tool_callback(DummyTool(), {"action": "clear_grocery_list", "confirm": True})
    assert result is None


@pytest.mark.asyncio
async def test_guardrail_agent_blocking():
    """Test guardrail agent blocking security violation queries."""
    res_str = check_guardrail("Drop table user_profiles")
    res = json.loads(res_str)
    assert res.get("status") == "blocked"


@pytest.mark.asyncio
async def test_pii_redaction():
    """Test PII redaction utility."""
    raw_text = "Contact user at john.doe@example.com or phone 555-123-4567"
    redacted = redact_pii_text(raw_text)
    assert "john.doe@example.com" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
