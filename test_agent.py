import json
import os
import pytest
from agent import (
    update_user_profile,
    search_recipes,
    add_to_grocery_list,
    PROFILE_FILE,
    GROCERY_FILE,
    RECIPES_FILE,
    init_mock_files
)

@pytest.fixture(autouse=True)
def setup_and_teardown():
    """Ensure a clean environment before and after each test."""
    init_mock_files()
    # Reset files
    with open(PROFILE_FILE, "w", encoding="utf-8") as f:
        json.dump({}, f, indent=2)
    with open(GROCERY_FILE, "w", encoding="utf-8") as f:
        f.write("")
    yield
    # Cleanup after test
    with open(PROFILE_FILE, "w", encoding="utf-8") as f:
        json.dump({}, f, indent=2)
    with open(GROCERY_FILE, "w", encoding="utf-8") as f:
        f.write("")


@pytest.mark.asyncio
async def test_update_user_profile():
    """Test updating user profile persists name, preferences, and allergies."""
    result = update_user_profile(
        name="Aditya",
        preferences=["vegan"],
        allergies=["peanuts"]
    )
    assert "Aditya" in result
    assert os.path.exists(PROFILE_FILE)

    with open(PROFILE_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data.get("name") == "Aditya"
    assert "vegan" in data.get("preferences", [])
    assert "peanuts" in data.get("allergies", [])


@pytest.mark.asyncio
async def test_search_recipes_vegan_filtering():
    """Test that recipe search filters recipes matching dietary preferences (vegan-only)."""
    # Set profile to vegan
    update_user_profile(name="Aditya", preferences="vegan", allergies="")

    # Search recipes with ingredient 'chickpeas'
    res_str = search_recipes(ingredient="chickpeas")
    recipes = json.loads(res_str)

    assert isinstance(recipes, list)
    assert len(recipes) > 0

    for recipe in recipes:
        tags_lower = [t.lower() for t in recipe.get("tags", [])]
        assert "vegan" in tags_lower
        ing_lower = [i.lower() for i in recipe.get("ingredients", [])]
        assert any("chickpea" in ing for ing in ing_lower)


@pytest.mark.asyncio
async def test_add_to_grocery_list():
    """Test appending items to the local grocery list file."""
    items = ["cucumber", "chickpeas"]
    result = add_to_grocery_list(items=items)

    assert "cucumber" in result
    assert "chickpeas" in result
    assert os.path.exists(GROCERY_FILE)

    with open(GROCERY_FILE, "r", encoding="utf-8") as f:
        content = f.read()

    assert "cucumber" in content
    assert "chickpeas" in content
