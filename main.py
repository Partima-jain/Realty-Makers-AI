import os
import asyncio
from fastapi import FastAPI
from pydantic import BaseModel
from pinecone import Pinecone
from dotenv import load_dotenv
import aiomysql

from utils.database import (
    fetch_properties, log_unanswered_question, get_unanswered_questions,
    get_property_by_id, get_db_connection
)
from utils.openai_helper import get_embedding, batch_verify_and_describe_properties
from utils.property_helper import make_property_url,prepare_description
from utils.pinecone_helper import upsert_property, get_index
from utils.answered_questions import store_answered_question

load_dotenv()

app = FastAPI()
pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
PINECONE_INDEX_NAME = os.getenv("PINECONE_INDEX")
index = pc.Index(PINECONE_INDEX_NAME)
class SearchRequest(BaseModel):
    query: str

class AnswerUnansweredRequest(BaseModel):
    question_id: int
    answer: str

@app.post("/answer-unanswered")
async def answer_unanswered_question(request: AnswerUnansweredRequest):
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute(
                "UPDATE unanswered_questions SET answer=%s, answered=1 WHERE id=%s",
                (request.answer, request.question_id)
            )
            await conn.commit()
        conn.close()
        return {"status": "success", "id": request.question_id}
    except Exception as e:
        print(f"DB error (answer_unanswered_question): {e}")
        return {"status": "error", "detail": str(e)}

@app.post("/search")
async def search_properties(request: SearchRequest):
    try:
        query_embedding = await asyncio.to_thread(get_embedding, request.query)
        index = get_index()
        
        res = await asyncio.to_thread(
            index.query,
            vector=query_embedding,
            top_k=10,
            include_metadata=True
        )
        
        matches = res.get("matches", [])
        RELEVANCE_THRESHOLD = 0.75
        
        filtered_matches = [
            match for match in matches 
            if match.get("score", 0) >= RELEVANCE_THRESHOLD
        ]
        
        if not filtered_matches:
            conn = await get_db_connection()
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT answer FROM unanswered_questions WHERE question=%s AND answered=1 LIMIT 1",
                    (request.query,)
                )
                row = await cur.fetchone()
            conn.close()
            if row and row.get("answer"):
                return {
                    "status": True,
                    "results": [],
                    "answer": row["answer"]
                }
            await log_unanswered_question(request.query)
            return {
                "status": False,
                "results": [],
                "message": "No relevant properties found. Logged for review."
            }
        
        batch_size = 5 
        all_results = []
        
        for i in range(0, len(filtered_matches), batch_size):
            batch = filtered_matches[i:i+batch_size]
            batch_results = await batch_verify_and_describe_properties(request.query, batch)
            
            for result in batch_results:
                original_match = next((m for m in batch if m.get("id") == result.get("id")), None)
                similarity_score = original_match.get("score", 0) if original_match else 0
                
                all_results.append({
                    "id": result.get("id", ""),
                    "property_title": result.get("title", ""),
                    "url": make_property_url(result.get("id", ""), result.get("title", "")),
                    "description": result.get("description", ""),
                    "similarity_score": similarity_score
                })
                
                if len(all_results) >= 3:
                    break
            
            if len(all_results) >= 3:
                break
        
        if not all_results:
            await log_unanswered_question(request.query)
            return {
                "status": False,
                "results": [],
                "message": "No relevant properties found. Logged for review."
            }
        else:
            await store_answered_question(request.query)
        return {"status": True,"results": all_results[:3]}
    except Exception as e:
        print(f"Search error: {e}")
        return {"status": False, "message": "Search error occurred."}

@app.post("/reindex")
async def reindex():
    try:
        rows = await fetch_properties()
        tasks = [upsert_property(row) for row in rows]
        await asyncio.gather(*tasks)
        return {"status": "reindexed", "count": len(rows)}
    except Exception as e:
        return {"status": "error", "detail": str(e)}

@app.post("/add-property/{property_id}")
async def add_property_vector(property_id: int):
    try:
        row = await get_property_by_id(property_id)
        if not row:
            return {"error": "Property not found"}
        inserted_id = await upsert_property(row)
        return {"status": "vector added", "id": inserted_id}
    except Exception as e:
        print(f"Add property error: {e}")
        return {"error": str(e)}

@app.get("/unanswered-questions")
async def get_unanswered_questions_endpoint():
    try:
        conn = await get_db_connection()
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT id, question, answered, answer FROM unanswered_questions WHERE show_to_admin=1")
            rows = await cur.fetchall()
        conn.close()
        return {"questions": rows}
    except Exception as e:
        print(f"DB error (get_unanswered_questions): {e}")
        return {"questions": []}

@app.post("/hide-unanswered-question/{question_id}")
async def hide_unanswered_question(question_id: int):
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute(
                "UPDATE unanswered_questions SET show_to_admin=0 WHERE id=%s",
                (question_id,)
            )
            await conn.commit()
        conn.close()
        return {"status": "success", "id": question_id}
    except Exception as e:
        print(f"DB error (hide_unanswered_question): {e}")
        return {"status": "error", "detail": str(e)}


@app.get("/suggested-questions")
async def get_suggested_questions():
    try:
        conn = await get_db_connection()
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("""
                SELECT question, COUNT(*) as count 
                FROM answered_questions 
                GROUP BY question 
                ORDER BY count DESC, MAX(created_at) DESC 
                LIMIT 3
            """)
            rows = await cur.fetchall()
        conn.close()
        return {"suggested_questions": rows}
    except Exception as e:
        print(f"DB error (get_suggested_questions): {e}")
        return {"suggested_questions": []}



