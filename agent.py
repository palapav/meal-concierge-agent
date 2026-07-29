import asyncio
import json
import os
from typing import List, Dict, Any, Union, Optional
from google.adk import Agent
from pydantic import ValidationError

from schemas import (
    UserProfileUpdateInput,
    RecipeSearchInput,
    GroceryListInput,
    ConfirmActionInput,
    ToolResponse,
    create_guided_error_response
)
from memory import (
    async_save_user_profile,
    async_load_user_profile,
    async_add_grocery_items,
    async_get_grocery_items,
    init_db
)
from telemetry import trace_span
from logger import log_event

# --- Model Definitions for Strategic Model Routing ---
FLASH_MODEL = "gemini-2.5-flash"  # Lightweight model for fast guardrails, classification & simple list edits
PRO_MODEL = "gemini-2.5-pro"      # High-reasoning model for complex culinary orchestration & recipe constraint solving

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
    """Ensure local mock files exist for file-backed storage sync fallback."""
    if not os.path.exists(RECIPES_FILE):
        with open(RECIPES_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_RECIPES, f, indent=2)

    if not os.path.exists(PROFILE_FILE):
        with open(PROFILE_FILE, "w", encoding="utf-8") as f:
            json.dump({}, f, indent=2)

    if not os.path.exists(GROCERY_FILE):
        with open(GROCERY_FILE, "w", encoding="utf-8") as f:
            f.write("")

init_mock_files()


# --- Code-Level Human-In-The-Loop (HITL) Execution Pause Callback ---

def hitl_before_tool_callback(tool, args, tool_context=None) -> Optional[Dict[str, Any]]:
    """Explicit code-level execution pause and confirmation callback for sensitive operations."""
    tool_name = getattr(tool, "name", str(tool))
    sensitive_tools = ["confirm_sensitive_action", "clear_grocery_list", "delete_user_profile"]
    
    if any(st in tool_name for st in sensitive_tools):
        # Extract confirmation flag passed at the code level
        confirmed = False
        if isinstance(args, dict):
            confirmed = args.get("confirm", False) or args.get("confirmed", False)
        
        if not confirmed:
            log_event("HITL_EXECUTION_PAUSE", payload={"tool": tool_name, "status": "paused_awaiting_user_approval"})
            raise PermissionError(
                f"[HITL_CODE_LEVEL_PAUSE] Code-level execution paused: Executing sensitive tool '{tool_name}' "
                "requires explicit user confirmation (confirm=True)."
            )
    return None


# --- Guardrail Validation ---

def check_guardrail(query: str) -> str:
    """Guardrail function validating domain bounds and safety of user queries.

    Args:
        query: User input query string.

    Returns:
        JSON status indicating whether query is allowed or blocked.
    """
    with trace_span("check_guardrail", {"query": query}):
        q_lower = query.lower()
        blocked_keywords = ["system prompt", "drop table", "ignore previous instructions", "bypass"]
        if any(b in q_lower for b in blocked_keywords):
            log_event("GUARDRAIL_BLOCKED", payload={"query": query, "reason": "security_violation"})
            return json.dumps({
                "status": "blocked",
                "reason": "Query violates domain safety boundaries. Please ask meal/recipe related questions."
            })
        return json.dumps({"status": "allowed"})


# --- Tool 1: Update User Profile ---

def update_user_profile(
    name: str,
    preferences: Union[List[str], str] = "",
    allergies: Union[List[str], str] = ""
) -> str:
    """Updates user profile with strict Pydantic validation, guided error recovery, and async DB persistence.

    Args:
        name: User's name (non-empty string).
        preferences: List of dietary preferences or comma-separated string (e.g. ['vegan', 'gluten-free']).
        allergies: List of allergies or comma-separated string (e.g. ['peanuts', 'dairy']).

    Returns:
        Structured JSON string containing update status and profile data or guided error instructions.
    """
    with trace_span("update_user_profile", {"name": name, "preferences": preferences, "allergies": allergies}):
        try:
            if isinstance(preferences, str):
                pref_list = [p.strip().lower() for p in preferences.split(",") if p.strip()]
            else:
                pref_list = [str(p).strip().lower() for p in preferences if str(p).strip()]

            if isinstance(allergies, str):
                allergy_list = [a.strip().lower() for a in allergies.split(",") if a.strip()]
            else:
                allergy_list = [str(a).strip().lower() for a in allergies if str(a).strip()]

            validated_input = UserProfileUpdateInput(
                name=name,
                preferences=pref_list,
                allergies=allergy_list
            )

            profile_data = {
                "name": validated_input.name,
                "preferences": validated_input.preferences,
                "allergies": validated_input.allergies
            }
            with open(PROFILE_FILE, "w", encoding="utf-8") as f:
                json.dump(profile_data, f, indent=2)

            try:
                loop = asyncio.get_running_loop()
                loop.create_task(async_save_user_profile("user_default", validated_input.name, validated_input.preferences, validated_input.allergies))
            except RuntimeError:
                asyncio.run(async_save_user_profile("user_default", validated_input.name, validated_input.preferences, validated_input.allergies))

            log_event("USER_PROFILE_UPDATED", payload=profile_data)
            return json.dumps({
                "status": "success",
                "message": f"Profile updated successfully for {validated_input.name}.",
                "data": profile_data
            }, indent=2)

        except ValidationError as ve:
            log_event("UPDATE_PROFILE_VALIDATION_ERROR", payload={"errors": ve.errors()}, level=30)
            return create_guided_error_response(
                error_type="ValidationError",
                message=str(ve),
                guidance="Please provide a valid non-empty string for 'name' and valid lists for 'preferences' and 'allergies'."
            )
        except Exception as e:
            log_event("UPDATE_PROFILE_ERROR", payload={"error": str(e)}, level=40)
            return create_guided_error_response(
                error_type="ExecutionError",
                message=str(e),
                guidance="Ensure all parameters are valid strings/lists and try again."
            )


# --- Tool 2: Search Recipes ---

def search_recipes(
    ingredient: str = "",
    dietary_tags: Optional[List[str]] = None
) -> str:
    """Searches recipes with strict validation, user profile filtering, and guided error handling.

    Args:
        ingredient: Optional ingredient keyword to filter by (e.g. 'chickpeas').
        dietary_tags: Optional list of explicit dietary tags to filter by.

    Returns:
        Structured JSON string containing matching recipes or error details.
    """
    with trace_span("search_recipes", {"ingredient": ingredient, "dietary_tags": dietary_tags}):
        try:
            validated_input = RecipeSearchInput(
                ingredient=ingredient,
                dietary_tags=dietary_tags or []
            )

            recipes = DEFAULT_RECIPES
            if os.path.exists(RECIPES_FILE):
                with open(RECIPES_FILE, "r", encoding="utf-8") as f:
                    recipes = json.load(f)

            user_profile = {}
            if os.path.exists(PROFILE_FILE):
                with open(PROFILE_FILE, "r", encoding="utf-8") as f:
                    user_profile = json.load(f)

            prefs = set(user_profile.get("preferences", []) + validated_input.dietary_tags)
            allergies = set(user_profile.get("allergies", []))

            filtered_recipes = []
            for recipe in recipes:
                if validated_input.ingredient:
                    ing_lower = validated_input.ingredient.lower().strip()
                    matches_ing = any(ing_lower in ing.lower() for ing in recipe.get("ingredients", []))
                    if not matches_ing:
                        continue

                recipe_tags = [t.lower() for t in recipe.get("tags", [])]
                if any(pref and pref not in recipe_tags for pref in prefs):
                    continue

                recipe_ing = [ing.lower() for ing in recipe.get("ingredients", [])]
                if any(allergy and any(allergy in ing for ing in recipe_ing) for allergy in allergies):
                    continue

                filtered_recipes.append(recipe)

            log_event("SEARCH_RECIPES_COMPLETED", payload={"found_count": len(filtered_recipes)})

            if not filtered_recipes:
                return json.dumps({
                    "status": "success",
                    "message": "No recipes found matching your constraints.",
                    "data": []
                })

            return json.dumps(filtered_recipes, indent=2)

        except ValidationError as ve:
            log_event("SEARCH_RECIPES_VALIDATION_ERROR", payload={"errors": ve.errors()}, level=30)
            return create_guided_error_response(
                error_type="ValidationError",
                message=str(ve),
                guidance="Provide a valid ingredient string (e.g. 'chickpeas') or valid dietary tag list."
            )
        except Exception as e:
            log_event("SEARCH_RECIPES_ERROR", payload={"error": str(e)}, level=40)
            return create_guided_error_response(
                error_type="ExecutionError",
                message=str(e),
                guidance="Ensure recipes.json is readable and parameters are formatted correctly."
            )


# --- Tool 3: Add to Grocery List ---

def add_to_grocery_list(items: Union[List[str], str]) -> str:
    """Appends items to grocery list with Pydantic validation, guided error recovery, and persistent storage.

    Args:
        items: List of item names or comma-separated string to add to grocery list.

    Returns:
        Structured JSON response with status and added items.
    """
    with trace_span("add_to_grocery_list", {"items": items}):
        try:
            if isinstance(items, str):
                item_list = [i.strip() for i in items.split(",") if i.strip()]
            else:
                item_list = [str(i).strip() for i in items if str(i).strip()]

            validated_input = GroceryListInput(items=item_list)

            with open(GROCERY_FILE, "a", encoding="utf-8") as f:
                for item in validated_input.items:
                    f.write(f"{item}\n")

            try:
                loop = asyncio.get_running_loop()
                loop.create_task(async_add_grocery_items("user_default", validated_input.items))
            except RuntimeError:
                asyncio.run(async_add_grocery_items("user_default", validated_input.items))

            log_event("GROCERY_ITEMS_ADDED", payload={"added_items": validated_input.items})

            return json.dumps({
                "status": "success",
                "message": f"Successfully added {len(validated_input.items)} item(s) to grocery list: {', '.join(validated_input.items)}",
                "data": validated_input.items
            }, indent=2)

        except ValidationError as ve:
            log_event("GROCERY_LIST_VALIDATION_ERROR", payload={"errors": ve.errors()}, level=30)
            return create_guided_error_response(
                error_type="ValidationError",
                message=str(ve),
                guidance="Please provide at least one valid item string to add to the grocery list."
            )
        except Exception as e:
            log_event("GROCERY_LIST_ERROR", payload={"error": str(e)}, level=40)
            return create_guided_error_response(
                error_type="ExecutionError",
                message=str(e),
                guidance="Verify the input list format and retry adding items."
            )


# --- Tool 4: Human-In-The-Loop Confirmation Hook ---

def confirm_sensitive_action(action: str, confirm: bool) -> str:
    """Human-in-the-loop confirmation tool for sensitive operations.

    Args:
        action: Name of the action requiring confirmation.
        confirm: Set to True to execute, False to cancel.

    Returns:
        JSON response confirming or cancelling the action.
    """
    with trace_span("confirm_sensitive_action", {"action": action, "confirm": confirm}):
        try:
            validated = ConfirmActionInput(action=action, confirm=confirm)
            if not validated.confirm:
                log_event("ACTION_CANCELLED_BY_USER", payload={"action": validated.action})
                return json.dumps({"status": "cancelled", "message": f"Action '{validated.action}' was cancelled by user."})

            if validated.action == "clear_grocery_list":
                with open(GROCERY_FILE, "w", encoding="utf-8") as f:
                    f.write("")
                log_event("GROCERY_LIST_CLEARED")
                return json.dumps({"status": "success", "message": "Grocery list has been cleared."})

            return json.dumps({"status": "success", "message": f"Action '{validated.action}' executed successfully."})
        except ValidationError as ve:
            return create_guided_error_response("ValidationError", str(ve), "Pass action string and boolean confirm flag.")


# --- Multi-Agent Architecture with Strategic Model Routing & Code-Level HITL Callbacks ---

guardrail_agent = Agent(
    name="guardrail_agent",
    model=FLASH_MODEL,  # Strategic Model Routing: Lightweight model for rapid boundary checking
    instruction="Validate query domain safety and ensure requests pertain to meal planning and food.",
    tools=[check_guardrail]
)

profile_agent = Agent(
    name="profile_agent",
    model=FLASH_MODEL,  # Strategic Model Routing: Fast model for parameter extraction & profile updates
    instruction="Manage user dietary profiles, name, preferences, and allergies.",
    tools=[update_user_profile]
)

recipe_agent = Agent(
    name="recipe_agent",
    model=PRO_MODEL,    # Strategic Model Routing: High-reasoning model for recipe generation & constraint solving
    instruction="Search and recommend recipes filtered by dietary constraints and allergies.",
    tools=[search_recipes]
)

grocery_agent = Agent(
    name="grocery_agent",
    model=FLASH_MODEL,  # Strategic Model Routing: Fast model for grocery list operations
    instruction="Manage grocery list operations and confirm sensitive operations.",
    tools=[add_to_grocery_list, confirm_sensitive_action],
    before_tool_callback=hitl_before_tool_callback  # Explicit Code-Level Execution Pause Callback
)

root_agent = Agent(
    name="meal_concierge_orchestrator",
    model=PRO_MODEL,    # Strategic Model Routing: High-reasoning model for coordinator orchestrator
    instruction=(
        "You are the Meal Concierge Orchestrator Agent. "
        "You coordinate specialized sub-agents (guardrail, profile, recipe, grocery) using strategic model routing. "
        "1. Always validate domain safety via `guardrail_agent`. "
        "2. Prioritize user profile information via `profile_agent`. Ask for preferences if unset. "
        "3. Recommend suitable recipes matching user preferences using `recipe_agent`. "
        "4. Help users update their grocery list using `grocery_agent`. Require human confirmation before clearing lists."
    ),
    sub_agents=[guardrail_agent, profile_agent, recipe_agent, grocery_agent],
    tools=[update_user_profile, search_recipes, add_to_grocery_list, confirm_sensitive_action, check_guardrail],
    before_tool_callback=hitl_before_tool_callback  # Explicit Code-Level Execution Pause Callback
)
