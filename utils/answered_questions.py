from pydantic import BaseModel
import aiomysql
from typing import Any, List

from utils.database import get_db_connection

class SuggestedQuestion(BaseModel):
    question: str
    answer: str

async def store_answered_question(question: str):
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO answered_questions (question) VALUES (%s)",
                (question,)
            )
            await conn.commit()
        conn.close()
    except Exception as e:
        print(f"DB error (store_answered_question): {e}")
