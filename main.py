import os
import asyncio  # <-- Add this import
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
import aiomysql
import httpx
from openai import OpenAI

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

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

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

async def check_property_exists(filters: dict) -> bool:
    city = None
    locality = None
    state = None
    min_price = filters.get("minPrice")
    max_price = filters.get("maxPrice")
    location = filters.get("location")
    if location:
        parts = [p.strip() for p in location.split(",")]
        if len(parts) == 2:
            locality, city = parts
        elif len(parts) == 1:
            city = parts[0]
    state = filters.get("state")

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                "https://rm-be.perimattic.dev/api/submitlisting/getlisting/",
                timeout=10
            )
            print("Response status code:", response.status_code)
            if response.status_code == 404:
                print("Error: Endpoint /api/submitlisting/getlisting not found (404). Check the backend URL or route.")
                return False
            if response.status_code != 200 and response.status_code != 304:
                print(f"Error: Received status code {response.status_code} from property API")
                return False
            if response.headers.get("content-type", "").startswith("application/json"):
                data = response.json()
            else:
                print(f"Error: Non-JSON response received: {response.text}")
                return False
            properties = data.get("listing", [])
    except Exception as e:
        print(f"Error checking property existence: {e}")
        return False

    def safe_lower(val):
        return val.lower() if isinstance(val, str) else ""

    def matches(prop):
        if prop.get("property_status") != "Approved":
            return False
        if location and location.lower() not in safe_lower(prop.get("address", "")):
            return False
        if filters.get("saleType"):
            sale_types = [t.strip().lower() for t in filters["saleType"].split(",")]
            if not any(sale_type == safe_lower(prop.get("sale_type")) for sale_type in sale_types):
                return False
        if filters.get("category"):
            categories = [c.strip().lower() for c in filters["category"].split(",")]
            if not any(category == safe_lower(prop.get("project_type")) for category in categories):
                return False
        if filters.get("propertyType"):
            property_types = [pt.strip().lower() for pt in filters["propertyType"].split(",")]
            if not any(pt in safe_lower(prop.get("project_title")) for pt in property_types):
                return False
        if filters.get("configuration"):
            import re
            config_values = [cfg.strip().lower() for cfg in filters["configuration"].split(",")]
            prop_bedrooms = str(prop.get("bedrooms")) if prop.get("bedrooms") is not None else None
            config_match_any = False
            for config in config_values:
                config_match = re.search(r'(\d+)\s*bhk', config)
                config_bedrooms = config_match.group(1) if config_match else None
                if config_bedrooms and prop_bedrooms and config_bedrooms == prop_bedrooms:
                    config_match_any = True
                    break
                if config in safe_lower(prop.get("property_title", "")):
                    config_match_any = True
                    break
            if not config_match_any:
                return False
        if filters.get("constructionStatus"):
            statuses = [s.strip().lower() for s in filters["constructionStatus"].split(",")]
            if not any(status == safe_lower(prop.get("status")) for status in statuses):
                return False
        if filters.get("furnishing"):
            furnishings = [f.strip().lower() for f in filters["furnishing"].split(",")]
            if not any(furnishing == safe_lower(prop.get("furnishing")) for furnishing in furnishings):
                return False
        if filters.get("transactionType"):
            transaction_types = [t.strip().lower() for t in filters["transactionType"].split(",")]
            if not any(tt == safe_lower(prop.get("transaction_type")) for tt in transaction_types):
                return False
        if filters.get("amenities"):
            required_amenities = [a.strip().lower() for a in filters["amenities"].split(",")]
            prop_amenities = safe_lower(prop.get("amenities"))
            if not any(a in prop_amenities for a in required_amenities):
                return False
        price_str = prop.get("price")
        try:
            price = int(price_str) if price_str is not None and str(price_str).isdigit() else None
        except Exception:
            price = None
        if min_price is not None:
            try:
                if price is None or price < int(min_price):
                    return False
            except Exception:
                return False
        if max_price is not None:
            try:
                if price is None or price > int(max_price):
                    return False
            except Exception:
                return False
        return True

    filtered = [prop for prop in properties if matches(prop)]
    print(f"Filtered properties count: {len(filtered)}")
    return len(filtered) > 0

openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

async def classify_query(query: str) -> str:
    prompt = f"""
Classify the following user query as one of:
- "property_search" (if the user is searching for any kind of property in any way)
- "general_question" (if the user is asking a general question not related to property search)
- "unanswerable" (if the question is very specific, wrong, or cannot be answered by GPT or anyone)

Query: "{query}"

Return only one of: property_search, general_question, unanswerable.
"""
    try:
        response = await asyncio.to_thread(
            openai_client.chat.completions.create,
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "Classify user queries for property chatbot."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=10,
            temperature=0,
        )
        result = response.choices[0].message.content.strip().lower()
        return result
    except Exception as e:
        print(f"Classification error: {e}")
        return "unanswerable"

async def get_general_answer(query: str) -> str:
    prompt = f"""
You are an expert assistant. Answer the following general question in a concise and helpful way:

Question: "{query}"
"""
    try:
        response = await asyncio.to_thread(
            openai_client.chat.completions.create,
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a helpful assistant for general questions."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=200,
            temperature=0.7,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"General answer error: {e}")
        return "Sorry, I couldn't answer your question."

@app.post("/search")
async def search_properties(request: SearchRequest):
    try:
        filters = {}
        query_type = await classify_query(request.query)
        print(f"Query classified as: {query_type}")

        if query_type == "property_search":
            try:
                filters = await query_to_filters(request.query)
                print(f"AI extracted filters: {filters}")
            except Exception as e:
                print(f"AI filter extraction error: {e}")
                filters = {}

            if not filters:
                filters = parse_query_to_filters(request.query)
                print(f"Regex extracted filters: {filters}")

            url = build_properties_url(filters)
            base_url = os.getenv("FRONTEND_BASE_URL", "https://rm-fe.perimattic.dev") + "/properties"

            if filters:
                property_exists = await check_property_exists(filters)
                if property_exists:
                    await store_answered_question(request.query)
                    return {
                        "status": True,
                        "properties_url": url,
                        "applied_filters": filters
                    }
                else:
                    return {
                        "status": False,
                        "properties_url": base_url,
                        "applied_filters": filters,
                        "answer": "No property is fulfilling this criteria. You can check available properties on https://rm-fe.perimattic.dev"
                    }
            else:
                query_type = "unanswerable"

        if query_type == "general_question":
            answer = await get_general_answer(request.query)
            return {
                "status": True,
                "properties_url": os.getenv("FRONTEND_BASE_URL", "https://rm-fe.perimattic.dev") + "/properties",
                "applied_filters": {},
                "answer": answer
            }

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



