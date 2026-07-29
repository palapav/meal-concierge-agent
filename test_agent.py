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
    PROFILE_FILE,
    GROCERY_FILE,
    init_mock_files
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

    with open(PROFILE_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data.get("name") == "Aditya"
    assert "vegan" in data.get("preferences", [])
    assert "peanuts" in data.get("allergies", [])


@pytest.mark.asyncio
async def test_update_user_profile_validation_failure():
    """Test that invalid name input triggers guided error response."""
    res_str = update_user_profile(name="   ", preferences="vegan")
    res = json.loads(res_str)
    assert res.get("status") == "error"
    assert "ValidationError" in res.get("message")
    assert "guidance" in res


@pytest.mark.asyncio
async def test_search_recipes_vegan_filtering():
    """Test recipe search filters recipes matching dietary preferences (vegan-only)."""
    update_user_profile(name="Aditya", preferences="vegan", allergies="")
    res_str = search_recipes(ingredient="chickpeas")
    recipes = json.loads(res_str)

    assert isinstance(recipes, list)
    assert len(recipes) > 0

    for recipe in recipes:
        tags_lower = [t.lower() for t in recipe.get("tags", [])]
        assert "vegan" in tags_lower


@pytest.mark.asyncio
async def test_add_to_grocery_list():
    """Test appending items to the local grocery list file."""
    items = ["cucumber", "chickpeas"]
    res_str = add_to_grocery_list(items=items)
    res = json.loads(res_str)

    assert res.get("status") == "success"
    assert "cucumber" in res.get("data", [])

    with open(GROCERY_FILE, "r", encoding="utf-8") as f:
        content = f.read()

    assert "cucumber" in content
    assert "chickpeas" in content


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


@pytest.mark.asyncio
async def test_multi_agent_structure():
    """Test multi-agent structure of root_agent."""
    assert len(root_agent.sub_agents) == 4
    sub_names = [a.name for a in root_agent.sub_agents]
    assert "guardrail_agent" in sub_names
    assert "profile_agent" in sub_names
    assert "recipe_agent" in sub_names
    assert "grocery_agent" in sub_names
