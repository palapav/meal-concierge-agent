import json
import os
from typing import List, Union, Dict, Any
from google.adk import Agent

# File paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RECIPES_FILE = os.path.join(BASE_DIR, "recipes.json")
PROFILE_FILE = os.path.join(BASE_DIR, "user_profile.json")
GROCERY_FILE = os.path.join(BASE_DIR, "grocery_list.txt")

DEFAULT_RECIPES = [
    {
        "id": 1,
        "name": "Chickpea Salad",
        "ingredients": ["chickpeas", "cucumber", "olive oil", "lemon juice", "salt"],
        "tags": ["vegan", "vegetarian", "gluten-free"]
    },
    {
        "id": 2,
        "name": "Tofu Vegetable Stir Fry",
        "ingredients": ["tofu", "broccoli", "bell pepper", "soy sauce", "rice"],
        "tags": ["vegan", "vegetarian", "gluten-free"]
    },
    {
        "id": 3,
        "name": "Avocado Toast",
        "ingredients": ["avocado", "whole wheat bread", "olive oil", "red pepper flakes"],
        "tags": ["vegan", "vegetarian"]
    },
    {
        "id": 4,
        "name": "Greek Salad",
        "ingredients": ["cucumber", "tomatoes", "feta cheese", "olives", "olive oil"],
        "tags": ["vegetarian", "gluten-free"]
    },
    {
        "id": 5,
        "name": "Grilled Chicken with Rice",
        "ingredients": ["chicken breast", "brown rice", "broccoli", "olive oil"],
        "tags": ["gluten-free", "non-vegetarian"]
    }
]

def init_mock_files() -> None:
    """Initialize mock data files if they do not already exist."""
    if not os.path.exists(RECIPES_FILE):
        with open(RECIPES_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_RECIPES, f, indent=2)

    if not os.path.exists(PROFILE_FILE):
        with open(PROFILE_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f, indent=2)

    if not os.path.exists(GROCERY_FILE):
        with open(GROCERY_FILE, "w", encoding="utf-8") as f:
            f.write("")

# Ensure files are present
init_mock_files()


def update_user_profile(
    name: str,
    preferences: Union[List[str], str] = "",
    allergies: Union[List[str], str] = ""
) -> str:
    """Updates the local user profile with name, dietary preferences, and allergies.

    Args:
        name: User's name.
        preferences: List of dietary preferences (e.g. ['vegan', 'gluten-free']) or comma-separated string.
        allergies: List of food allergies (e.g. ['peanuts', 'dairy']) or comma-separated string.

    Returns:
        Confirmation string indicating successful update of user profile.
    """
    if isinstance(preferences, str):
        pref_list = [p.strip().lower() for p in preferences.split(",") if p.strip()]
    else:
        pref_list = [str(p).strip().lower() for p in preferences if str(p).strip()]

    if isinstance(allergies, str):
        allergy_list = [a.strip().lower() for a in allergies.split(",") if a.strip()]
    else:
        allergy_list = [str(a).strip().lower() for a in allergies if str(a).strip()]

    profile = {
        "name": name,
        "preferences": pref_list,
        "allergies": allergy_list
    }

    with open(PROFILE_FILE, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2)

    return f"Profile updated successfully for {name}. Preferences: {pref_list}, Allergies: {allergy_list}"


def search_recipes(ingredient: str = "") -> str:
    """Searches recipes matching ingredient and filters based on user dietary preferences and allergies.

    Args:
        ingredient: Optional ingredient keyword to filter recipes by (e.g. 'chickpeas').

    Returns:
        JSON string or human readable list of matching recipes.
    """
    recipes = DEFAULT_RECIPES
    if os.path.exists(RECIPES_FILE):
        try:
            with open(RECIPES_FILE, "r", encoding="utf-8") as f:
                recipes = json.load(f)
        except Exception:
            recipes = DEFAULT_RECIPES

    user_profile = {}
    if os.path.exists(PROFILE_FILE):
        try:
            with open(PROFILE_FILE, "r", encoding="utf-8") as f:
                user_profile = json.load(f)
        except Exception:
            user_profile = {}

    prefs = user_profile.get("preferences", [])
    allergies = user_profile.get("allergies", [])

    filtered_recipes = []
    for recipe in recipes:
        # Check ingredient filter if provided
        if ingredient:
            ing_lower = ingredient.lower().strip()
            matches_ing = any(ing_lower in ing.lower() for ing in recipe.get("ingredients", []))
            if not matches_ing:
                continue

        # Check dietary preferences
        recipe_tags = [t.lower() for t in recipe.get("tags", [])]
        violates_pref = False
        for pref in prefs:
            if pref and pref not in recipe_tags:
                violates_pref = True
                break
        if violates_pref:
            continue

        # Check allergies
        recipe_ingredients = [ing.lower() for ing in recipe.get("ingredients", [])]
        violates_allergy = False
        for allergy in allergies:
            if any(allergy in ing for ing in recipe_ingredients):
                violates_allergy = True
                break
        if violates_allergy:
            continue

        filtered_recipes.append(recipe)

    if not filtered_recipes:
        return "No recipes found matching your constraints."

    return json.dumps(filtered_recipes, indent=2)


def add_to_grocery_list(items: Union[List[str], str]) -> str:
    """Appends grocery items to local grocery_list.txt.

    Args:
        items: Single ingredient string, comma-separated string, or list of strings to add to grocery list.

    Returns:
        Confirmation message detailing added items.
    """
    if isinstance(items, str):
        item_list = [i.strip() for i in items.split(",") if i.strip()]
    else:
        item_list = [str(i).strip() for i in items if str(i).strip()]

    if not item_list:
        return "No items provided to add to grocery list."

    with open(GROCERY_FILE, "a", encoding="utf-8") as f:
        for item in item_list:
            f.write(f"{item}\n")

    return f"Successfully added {len(item_list)} item(s) to grocery list: {', '.join(item_list)}"


root_agent = Agent(
    name="meal_concierge_agent",
    instruction=(
        "You are a Meal Concierge Agent. "
        "Your role is to assist users with recipe recommendations, profile management, and grocery list creation. "
        "Prioritize the user's profile: check if dietary preferences/allergies are set, and ask for preferences if empty. "
        "Always use `search_recipes` to find meal ideas that match their dietary constraints and allergies. "
        "Offer to append needed ingredients to their grocery list using `add_to_grocery_list`."
    ),
    tools=[update_user_profile, search_recipes, add_to_grocery_list]
)
