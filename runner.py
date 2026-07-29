import asyncio
import os
import sys
import json
from typing import List, Dict, Any

from agent import root_agent, update_user_profile, search_recipes, add_to_grocery_list, check_guardrail
from memory import (
    async_save_message,
    compact_history,
    async_load_user_profile,
    init_db
)
from logger import log_event
from telemetry import trace_span
from secret_manager import secret_manager

try:
    from google.adk import Runner
    from google.adk.sessions import DatabaseSessionService
    from google.genai import types
    ADK_AVAILABLE = True
except ImportError:
    ADK_AVAILABLE = False


def handle_local_intent(user_input: str) -> str:
    """Fallback local intent parser when LLM API Key is unavailable."""
    with trace_span("handle_local_intent", {"input": user_input}):
        # Check guardrail first
        guardrail_res = json.loads(check_guardrail(user_input))
        if guardrail_res.get("status") == "blocked":
            return guardrail_res.get("reason", "Query blocked by guardrails.")

        text = user_input.lower().strip()
        
        # Profile update intent
        if "my name is" in text or "i'm " in text or "i am " in text or "preference" in text:
            name = "User"
            prefs = []
            allergies = []
            
            if "my name is" in text:
                parts = text.split("my name is")
                name_part = parts[1].strip().split()[0].rstrip(".,!")
                name = name_part.capitalize()
                
            if "vegan" in text:
                prefs.append("vegan")
            if "vegetarian" in text:
                prefs.append("vegetarian")
            if "gluten-free" in text or "gluten free" in text:
                prefs.append("gluten-free")
                
            if "allergic to" in text:
                parts = text.split("allergic to")
                allergy_part = parts[1].strip().split()[0].rstrip(".,!")
                allergies.append(allergy_part)

            return update_user_profile(name=name, preferences=prefs, allergies=allergies)

        # Grocery list intent
        elif "add " in text and ("grocery" in text or "list" in text):
            items = []
            if "add " in text:
                content = text.split("add ")[1]
                if " to " in content:
                    content = content.split(" to ")[0]
                raw_items = content.replace(" and ", ",").split(",")
                for i in raw_items:
                    cleaned = i.strip().rstrip(".,!")
                    if cleaned:
                        items.append(cleaned)
            if items:
                return add_to_grocery_list(items=items)
            else:
                return json.dumps({
                    "status": "error",
                    "message": "Please specify items to add to your grocery list.",
                    "guidance": "Provide items as a comma-separated list or array."
                })

        # Search recipes intent
        elif "recipe" in text or "make" in text or "cook" in text or "search" in text or "with" in text:
            ingredient = ""
            words = text.split()
            keywords = ["with", "for", "using"]
            for kw in keywords:
                if kw in words:
                    idx = words.index(kw)
                    if idx + 1 < len(words):
                        ingredient = words[idx + 1].rstrip(".,!?")
                        break
            if not ingredient and len(words) > 0:
                ingredient = words[-1].rstrip(".,!?")
            return search_recipes(ingredient=ingredient)

        else:
            return search_recipes()


async def run_interactive_session():
    print("=" * 65)
    print(" Welcome to the Meal Concierge Multi-Agent Terminal Playground!")
    print(" (Powered by ADK, Database Session Store, & OpenTelemetry)")
    print(" Type your message below. Type 'exit' or 'quit' to end session.")
    print("=" * 65)

    # Initialize persistent SQLite DB schema
    await init_db()

    api_key = secret_manager.get_secret("GEMINI_API_KEY") or secret_manager.get_secret("GOOGLE_API_KEY")
    has_api_key = bool(api_key)
    
    session_id = "session_default"
    user_id = "user_default"

    runner = None
    if ADK_AVAILABLE:
        try:
            # Use DatabaseSessionService for persistent sessions
            db_url = "sqlite+aiosqlite:///" + os.path.join(os.path.dirname(os.path.abspath(__file__)), "meal_concierge_sessions.db")
            session_service = DatabaseSessionService(db_url=db_url)
            try:
                await session_service.create_session(app_name="meal_concierge", user_id=user_id, session_id=session_id)
            except Exception:
                pass  # Session already exists
            runner = Runner(agent=root_agent, app_name="meal_concierge", session_service=session_service)
        except Exception as e:
            log_event("RUNNER_INIT_WARNING", payload={"error": str(e)}, level=30)
            runner = None

    while True:
        try:
            user_input = input("\nYou: ").strip()
            if not user_input or user_input.lower() in ("exit", "quit"):
                print("\nGoodbye!")
                break

            # Save user message to database
            await async_save_message(session_id, "user", user_input)

            # Compact history context window
            history = await compact_history(session_id, max_messages=6)
            log_event("CONTEXT_LOADED", payload={"session_id": session_id, "history_len": len(history)})

            response_text = ""
            if has_api_key and runner is not None:
                try:
                    content = types.Content(role="user", parts=[types.Part.from_text(text=user_input)])
                    async for event in runner.run_async(user_id=user_id, session_id=session_id, new_message=content):
                        if event.content and event.content.parts:
                            for part in event.content.parts:
                                if part.text:
                                    response_text += part.text
                except Exception as e:
                    log_event("ADK_RUNNER_FALLBACK", payload={"error": str(e)}, level=30)
                    response_text = handle_local_intent(user_input)
            else:
                response_text = handle_local_intent(user_input)

            if not response_text:
                response_text = handle_local_intent(user_input)

            # Save agent message to database
            await async_save_message(session_id, "agent", response_text)

            print(f"\nAgent: {response_text}")

        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye!")
            break


def main():
    asyncio.run(run_interactive_session())


if __name__ == "__main__":
    main()
