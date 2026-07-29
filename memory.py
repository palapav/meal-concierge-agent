import json
import os
import aiosqlite
from typing import List, Dict, Any, Optional
from logger import log_event

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "meal_concierge.db")


async def init_db() -> None:
    """Asynchronously initializes the SQLite persistent database schema."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id TEXT PRIMARY KEY,
                name TEXT,
                preferences TEXT,
                allergies TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS grocery_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                item TEXT,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS conversation_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT,
                role TEXT,
                content TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()
    log_event("DB_INITIALIZED", payload={"db_path": DB_PATH})


async def async_save_user_profile(user_id: str, name: str, preferences: List[str], allergies: List[str]) -> None:
    """Asynchronously persists user profile into SQLite database."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            INSERT INTO user_profiles (user_id, name, preferences, allergies, updated_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                name=excluded.name,
                preferences=excluded.preferences,
                allergies=excluded.allergies,
                updated_at=CURRENT_TIMESTAMP
        """, (user_id, name, json.dumps(preferences), json.dumps(allergies)))
        await db.commit()
    log_event("PROFILE_SAVED_ASYNC", payload={"user_id": user_id, "name": name, "preferences": preferences, "allergies": allergies})


async def async_load_user_profile(user_id: str) -> Dict[str, Any]:
    """Asynchronously loads user profile from SQLite database."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT name, preferences, allergies FROM user_profiles WHERE user_id = ?", (user_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                name, prefs_json, allergies_json = row
                return {
                    "name": name,
                    "preferences": json.loads(prefs_json) if prefs_json else [],
                    "allergies": json.loads(allergies_json) if allergies_json else []
                }
    return {}


async def async_add_grocery_items(user_id: str, items: List[str]) -> List[str]:
    """Asynchronously appends grocery items into SQLite database."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        for item in items:
            await db.execute("INSERT INTO grocery_items (user_id, item) VALUES (?, ?)", (user_id, item))
        await db.commit()
    log_event("GROCERY_ADDED_ASYNC", payload={"user_id": user_id, "items": items})
    return items


async def async_get_grocery_items(user_id: str) -> List[str]:
    """Asynchronously fetches all grocery items for user from SQLite database."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT item FROM grocery_items WHERE user_id = ? ORDER BY id ASC", (user_id,)) as cursor:
            rows = await cursor.fetchall()
            return [r[0] for r in rows]


async def async_save_message(session_id: str, role: str, content: str) -> None:
    """Asynchronously saves message to conversation history in SQLite database."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO conversation_history (session_id, role, content) VALUES (?, ?, ?)", (session_id, role, content))
        await db.commit()


async def compact_history(session_id: str, max_messages: int = 6) -> List[Dict[str, str]]:
    """History compaction mechanism: retrieves recent conversation history and compacts older context into a summary."""
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT role, content FROM conversation_history WHERE session_id = ? ORDER BY id ASC", (session_id,)) as cursor:
            rows = await cursor.fetchall()

    messages = [{"role": r[0], "content": r[1]} for r in rows]

    if len(messages) <= max_messages:
        return messages

    # Compact older messages into a single summary context entry
    older_messages = messages[:-max_messages]
    recent_messages = messages[-max_messages:]

    summary_text = f"[COMPACTED HISTORY SUMMARY of previous {len(older_messages)} turns: User discussed recipes and meal preferences]"
    compacted_history = [{"role": "system", "content": summary_text}] + recent_messages

    log_event("HISTORY_COMPACTED", payload={"session_id": session_id, "original_count": len(messages), "compacted_count": len(compacted_history)})
    return compacted_history
