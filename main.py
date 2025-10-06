import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
import aiomysql


from utils.database import (
    get_db_connection,log_unanswered_question
)
from utils.answered_questions import store_answered_question
from utils.openai_helper import query_to_filters
from utils.parsing import parse_query_to_filters,build_properties_url

load_dotenv()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
        filters = {}
        
        try:
            
            filters = await query_to_filters(request.query)
            print(f"AI extracted filters: {filters}")
        except Exception as e:
            print(f"AI filter extraction error: {e}")
            filters = {}
        
        if not filters:
            filters = parse_query_to_filters(request.query)
            print(f"Regex extracted filters: {filters}")
        
        if filters:
            url = build_properties_url(filters)
            await store_answered_question(request.query)
            
            return {
                "status": True,
                "properties_url": url,
                "applied_filters": filters
            }
        else:
            conn = await get_db_connection()
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    "SELECT answer FROM unanswered_questions WHERE question=%s AND answered=1 LIMIT 1",
                    (request.query,)
                )
                row = await cur.fetchone()
            conn.close()
            
            base_url = os.getenv("FRONTEND_BASE_URL", "https://rm-fe.perimattic.dev") + "/properties"
            
            if row and row.get("answer"):
                return {
                    "status": True,
                    "properties_url": base_url,
                    "applied_filters": {},
                    "answer": row["answer"]
                }
            else:
                await log_unanswered_question(request.query)
                
                
                
                return {
                    "status": False,
                    "properties_url": base_url,
                    "applied_filters": {},
                    "answer": "No relevant properties found. Your question has been logged for our team to review."
                }
    
    except Exception as e:
        print(f"Search error: {e}")
        base_url = os.getenv("FRONTEND_BASE_URL", "https://rm-fe.perimattic.dev") + "/properties"
        return {
            "status": False,
            "message": "Search error occurred.",
            "properties_url": base_url,
            "applied_filters": {}
        }
        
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



