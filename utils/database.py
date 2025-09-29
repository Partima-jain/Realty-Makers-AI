import aiomysql
import os
from typing import List, Dict, Any
from dotenv import load_dotenv
load_dotenv()

async def get_db_connection():
    return await aiomysql.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT")),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        db=os.getenv("DB_DATABASE"),
    )

async def fetch_properties() -> List[Dict[Any, Any]]:
    try:
        conn = await get_db_connection()
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM submit_listings")
            rows = await cur.fetchall()
        conn.close()
        return rows
    except Exception as e:
        print(f"DB error: {e}")
        return []

async def log_unanswered_question(question: str) -> None:
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO unanswered_questions (question, answered) VALUES (%s, %s)",
                (question, 0)
            )
            await conn.commit()
        conn.close()
    except Exception as e:
        print(f"DB error (log_unanswered_question): {e}")

async def get_unanswered_questions() -> List[Dict[Any, Any]]:
    try:
        conn = await get_db_connection()
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT id, question, answered, answer FROM unanswered_questions")
            rows = await cur.fetchall()
        conn.close()
        return rows
    except Exception as e:
        print(f"DB error (get_unanswered_questions): {e}")
        return []

async def get_property_by_id(property_id: int) -> Dict[Any, Any]:
    try:
        conn = await get_db_connection()
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM submit_listings WHERE id=%s", (property_id,))
            row = await cur.fetchone()
        conn.close()
        return row
    except Exception as e:
        print(f"DB error (get_property_by_id): {e}")
        return None

