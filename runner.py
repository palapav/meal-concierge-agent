import asyncio
import os
import sys
from agent import root_agent, update_user_profile, search_recipes, add_to_grocery_list
from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

def handle_local_intent(user_input: str) -> str:
    """Fallback local intent parser when LLM API Key is unavailable."""
    text = user_input.lower().strip()
    
    # Check profile update intent: e.g., "my name is X", "I am vegan"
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

    # Check grocery list intent: e.g. "add cucumber to my grocery list"
    elif "add " in text and ("grocery" in text or "list" in text):
        items = []
        if "add " in text:
            content = text.split("add ")[1]
            if " to " in content:
                content = content.split(" to ")[0]
            # split by 'and' or commas
            raw_items = content.replace(" and ", ",").split(",")
            for i in raw_items:
                cleaned = i.strip().rstrip(".,!")
                if cleaned:
                    items.append(cleaned)
        if items:
            return add_to_grocery_list(items=items)
        else:
            return "Please specify items to add to your grocery list."

    # Check search recipes intent: e.g. "what can I make with chickpeas" or "recipes for ..."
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
            # check last word
            ingredient = words[-1].rstrip(".,!?")
        return search_recipes(ingredient=ingredient)

    else:
        # Default profile check / recipe recommendation
        return search_recipes()


async def run_interactive_session():
    print("=" * 60)
    print("Welcome to the Meal Concierge Agent Terminal Playground!")
    print("Type your message below. Type 'exit' or 'quit' to end session.")
    print("=" * 60)

    has_api_key = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
    
    session_service = InMemorySessionService()
    user_id = "user_default"
    session_id = "session_default"
    
    try:
        await session_service.create_session(app_name="meal_concierge", user_id=user_id, session_id=session_id)
        runner = Runner(agent=root_agent, app_name="meal_concierge", session_service=session_service)
    except Exception as e:
        runner = None

    while True:
        try:
            user_input = input("\nYou: ").strip()
            if not user_input or user_input.lower() in ("exit", "quit"):
                print("\nGoodbye!")
                break
                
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
                    # Fallback on API key or runner error
                    response_text = handle_local_intent(user_input)
            else:
                response_text = handle_local_intent(user_input)

            if not response_text:
                response_text = handle_local_intent(user_input)

            print(f"\nAgent: {response_text}")
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye!")
            break


def main():
    asyncio.run(run_interactive_session())


if __name__ == "__main__":
    main()
