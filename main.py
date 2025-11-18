import os
import asyncio
import json
import tempfile
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
import aiomysql
import httpx
from openai import OpenAI
from pinecone import Pinecone, ServerlessSpec
from tqdm import tqdm
import time

from utils.database import (
    get_db_connection,log_unanswered_question
)
from utils.answered_questions import store_answered_question
from utils.openai_helper import query_to_filters
from utils.parsing import parse_query_to_filters,build_properties_url

load_dotenv()

app = FastAPI(title="Realty Makers API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

pinecone_client = None
if os.getenv("PINECONE_API_KEY"):
    pinecone_client = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))

upsert_progress = {
    "status": "idle",
    "progress": 0,
    "message": "",
    "details": {}
}

class SearchRequest(BaseModel):
    query: str
    category: Optional[str] = None

class AnswerUnansweredRequest(BaseModel):
    question_id: int
    answer: str

class QueryRequest(BaseModel):
    query: str
    top_k: int = 3
    score_threshold: float = 0.7

class UpsertRequest(BaseModel):
    file_path: str
    batch_size: int = 100

class IndexConfig(BaseModel):
    index_name: str
    dimension: int = 1536

def transform_query_for_search(query: str) -> str:
    import re
    transformed = query
    
    replacements = {
        r'\byou\b': 'APM Realty Makers',
        r'\byour\b': 'APM Realty Makers\'',
        r'\bYou\b': 'APM Realty Makers',
        r'\bYour\b': 'APM Realty Makers\'',
    }
    
    for pattern, replacement in replacements.items():
        transformed = re.sub(pattern, replacement, transformed)
    
    return transformed

def transform_answer_for_response(answer: str) -> str:
    if not answer:
        return answer
        
    transformed = answer
    
    replacements = {
        'APM Realty Makers ': 'We ',
        'APM Realty Makers\'': 'Our',
        'APM Realty Makers,': 'We,',
        'APM Realty Makers.': 'We.',
        'APM Realty Makers?': 'We?',
        'APM Realty Makers!': 'We!',
        'APM Realty Makers;': 'We;',
        'APM Realty Makers:': 'We:',
    }
    
    if transformed.startswith('APM Realty Makers '):
        transformed = 'We ' + transformed[18:]
    elif transformed.startswith('APM Realty Makers\''):
        transformed = 'Our' + transformed[18:]
    
    for old, new in replacements.items():
        transformed = transformed.replace(old, new)
    
    return transformed

async def search_knowledge_base(query: str) -> Optional[str]:
    if not embedding_service:
        return None
    
    try:
        result = embedding_service.get_best_answer(query, score_threshold=0.4)
        
        if result and result.get('similarity_score', 0) >= 0.4:
            answer = result.get('answer', '')
            transformed_answer = transform_answer_for_response(answer)
            print(f"Knowledge base match found with score: {result.get('similarity_score', 0):.3f}")
            return transformed_answer
        
        transformed_query = transform_query_for_search(query)
        print(f"No results with original query, trying transformed: {transformed_query}")
        
        result = embedding_service.get_best_answer(transformed_query, score_threshold=0.4)
        
        if result and result.get('similarity_score', 0) >= 0.4:
            answer = result.get('answer', '')
            transformed_answer = transform_answer_for_response(answer)
            print(f"Knowledge base match found with transformed query, score: {result.get('similarity_score', 0):.3f}")
            return transformed_answer
        
        print("No relevant answer found in knowledge base")
        return None
            
    except Exception as e:
        print(f"Knowledge base search error: {e}")
        return None

class EmbeddingService:
    def __init__(self, pinecone_api_key: str, openai_api_key: str, index_name: str = "realty-makers-qa"):
        self.pc = Pinecone(api_key=pinecone_api_key)
        self.openai_client = OpenAI(api_key=openai_api_key)
        self.index_name = index_name
        self.embedding_model = "text-embedding-3-small"
        self.dimension = 1536
        
    def get_index_info(self) -> Dict[str, Any]:
        try:
            index = self.pc.Index(self.index_name)
            stats = index.describe_index_stats()
            return {
                "exists": True,
                "name": self.index_name,
                "dimension": self.dimension,
                "total_vectors": stats.total_vector_count,
                "namespaces": stats.namespaces
            }
        except Exception as e:
            return {
                "exists": False,
                "name": self.index_name,
                "error": str(e)
            }
    
    def create_index(self) -> Dict[str, Any]:
        try:
            if self.index_name in [index.name for index in self.pc.list_indexes()]:
                return {
                    "success": False,
                    "message": f"Index {self.index_name} already exists"
                }
            
            self.pc.create_index(
                name=self.index_name,
                dimension=self.dimension,
                metric='cosine',
                spec=ServerlessSpec(
                    cloud='aws',
                    region='us-east-1'
                )
            )
            
            return {
                "success": True,
                "message": f"Index {self.index_name} created successfully",
                "index_name": self.index_name,
                "dimension": self.dimension
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to create index: {str(e)}"
            }
    
    def delete_index(self) -> Dict[str, Any]:
        try:
            self.pc.delete_index(self.index_name)
            return {
                "success": True,
                "message": f"Index {self.index_name} deleted successfully"
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to delete index: {str(e)}"
            }
    
    def generate_embedding(self, text: str) -> List[float]:
        try:
            response = self.openai_client.embeddings.create(
                input=text,
                model=self.embedding_model
            )
            return response.data[0].embedding
        except Exception as e:
            raise Exception(f"Failed to generate embedding: {str(e)}")
    
    def load_data(self, file_path: str) -> Dict[str, Any]:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return {
                "success": True,
                "data": data,
                "count": len(data),
                "message": f"Loaded {len(data)} Q&A pairs"
            }
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to load data: {str(e)}"
            }
    
    def process_embeddings(self, qa_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        try:
            vectors = []
            failed_embeddings = []
            
            for i, qa_item in enumerate(qa_data):
                try:
                    question = qa_item['question']
                    answer = qa_item['answer']
                    
                    combined_text = f"Question: {question}\nAnswer: {answer}"
                    
                    embedding = self.generate_embedding(combined_text)
                    
                    vector = {
                        'id': f"qa_{i}",
                        'values': embedding,
                        'metadata': {
                            'question': question,
                            'answer': answer,
                            'text_length': len(combined_text),
                            'embedding_model': self.embedding_model,
                            'created_at': time.time()
                        }
                    }
                    vectors.append(vector)
                    
                except Exception as e:
                    failed_embeddings.append({
                        "index": i,
                        "question": qa_item.get('question', 'Unknown'),
                        "error": str(e)
                    })
            
            return {
                "success": True,
                "vectors": vectors,
                "total_processed": len(vectors),
                "failed_count": len(failed_embeddings),
                "failed_embeddings": failed_embeddings,
                "message": f"Generated {len(vectors)} embeddings successfully"
            }
            
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to process embeddings: {str(e)}"
            }
    
    def upsert_vectors(self, vectors: List[Dict[str, Any]], batch_size: int = 100) -> Dict[str, Any]:
        try:
            index = self.pc.Index(self.index_name)
            
            total_upserted = 0
            failed_batches = []
            
            for i in range(0, len(vectors), batch_size):
                try:
                    batch = vectors[i:i + batch_size]
                    upsert_response = index.upsert(vectors=batch)
                    total_upserted += upsert_response.upserted_count
                except Exception as e:
                    failed_batches.append({
                        "batch_start": i,
                        "batch_end": min(i + batch_size, len(vectors)),
                        "error": str(e)
                    })
            
            return {
                "success": True,
                "total_upserted": total_upserted,
                "total_vectors": len(vectors),
                "failed_batches": failed_batches,
                "message": f"Upserted {total_upserted} vectors successfully"
            }
            
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to upsert vectors: {str(e)}"
            }
    
    def query_embeddings(self, query: str, top_k: int = 3, score_threshold: float = 0.5) -> Dict[str, Any]:
        try:
            if query.strip() == "":
                query = query.replace("you","APM Realty Makers")
            query_embedding = self.generate_embedding(query)
            
            index = self.pc.Index(self.index_name)
            results = index.query(
                vector=query_embedding,
                top_k=top_k,
                include_metadata=True,
                include_values=False
            )
            
            relevant_results = []
            for match in results['matches']:
                if match['score'] >= score_threshold:
                    relevant_results.append({
                        'question': match['metadata']['question'],
                        'answer': match['metadata']['answer'],
                        'similarity_score': match['score'],
                        'id': match['id']
                    })
            
            return {
                "success": True,
                "query": query,
                "results": relevant_results,
                "total_results": len(relevant_results),
                "message": f"Found {len(relevant_results)} relevant results"
            }
            
        except Exception as e:
            return {
                "success": False,
                "message": f"Failed to query embeddings: {str(e)}"
            }
    
    def get_best_answer(self, query: str, score_threshold: float = 0.4) -> Optional[Dict[str, Any]]:
        """Get best answer for a query"""
        result = self.query_embeddings(query, top_k=1, score_threshold=score_threshold)
        if result["success"] and result["results"]:
            return result["results"][0]
        return None

embedding_service = None
if pinecone_client and os.getenv("PINECONE_API_KEY"):
    embedding_service = EmbeddingService(
        pinecone_api_key=os.getenv("PINECONE_API_KEY"),
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        index_name=os.getenv("PINECONE_INDEX_NAME", "realty-makers-qa")
    )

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

    backend_url = os.getenv("BACKEND_BASE_URL", "https://rm-be.perimattic.dev")
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{backend_url}/api/submitlisting/getlisting/",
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
        if location:
            location_l = location.lower()
            address_l = safe_lower(prop.get("address", ""))
            locality_l = safe_lower(prop.get("locality", ""))
            city_l = safe_lower(prop.get("city", ""))
            if not (
                location_l in address_l or
                location_l in locality_l or
                location_l in city_l
            ):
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
            statuses = [s.strip().lower().replace(" ", "-") for s in filters["constructionStatus"].split(",")]
            prop_status = safe_lower(prop.get("status", "")).replace(" ", "-")
            if not any(status == prop_status for status in statuses):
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
            amenities_filter = filters.get("amenities")

            if isinstance(amenities_filter, str) and amenities_filter.strip():
                required_amenities = [
                    a.strip().lower().replace(" ", "_")
                    for a in amenities_filter.split(",")
                ]
            elif isinstance(amenities_filter, list):
                required_amenities = [
                    str(a).strip().lower().replace(" ", "_")
                    for a in amenities_filter
                ]
            else:
                required_amenities = []

            prop_amenities_raw = prop.get("amenities")

            if isinstance(prop_amenities_raw, str):
                prop_amenities_list = [
                    a.strip().lower().replace(" ", "_")
                    for a in prop_amenities_raw.split(",")
                    if a.strip()
                ]
            elif isinstance(prop_amenities_raw, list):
                prop_amenities_list = [
                    str(a).strip().lower().replace(" ", "_")
                    for a in prop_amenities_raw
                    if str(a).strip()
                ]
            else:
                prop_amenities_list = []

            if not any(a in prop_amenities_list for a in required_amenities):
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
You are an expert assistant with deep knowledge of India and Indian regions. Answer the following general question in a concise and helpful way, focusing on Indian context when relevant:

Question: "{query}"

Guidelines:
- If the question is about locations, weather, cities, or regions, prioritize Indian context
- For general questions, provide answers that are relevant to Indian users
- Keep responses concise and helpful
- Use Indian terminology and examples where appropriate
"""
    try:
        response = await asyncio.to_thread(
            openai_client.chat.completions.create,
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a helpful assistant with expertise in Indian geography, culture, and general knowledge. Provide answers that are relevant and useful for Indian users."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=200,
            temperature=0.7,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"General answer error: {e}")
        return "Sorry, I couldn't answer your question."

async def store_answered_question_with_category(query: str, category: str = "general"):
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            from datetime import datetime
            current_time = datetime.now()
            
            await cur.execute(
                "INSERT INTO answered_questions (question, category, created_at) VALUES (%s, %s, %s)",
                (query, category, current_time)
            )
            await conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error storing answered question: {e}")

def categorize_query(query: str) -> str:
    query_lower = query.lower()
    
    if any(word in query_lower for word in ['nri', 'hni', 'management', 'monitoring', 'property care', 'maintenance', 'inspection']):
        return "property_management"
    
    if any(word in query_lower for word in ['investment', 'advisory', 'roi', 'valuation', 'financial', 'loan', 'consultation']):
        return "investment_advisory"
    
    if any(word in query_lower for word in ['buy', 'sell', 'purchase', 'sale', 'listing', 'transaction']):
        return "buy_sell"
    
    if any(word in query_lower for word in ['land', 'development', 'layout', 'planning', 'builder', 'joint venture']):
        return "land_development"
    
    return "general"

def extract_property_type(query: str) -> Optional[str]:
    allowed_types = [
        "Flat/apartment",
        "Plot/land",
        "Commercial Office Space",
        "Independent House",
        "Warehouse/ Godown",
        "Villa"
    ]
    query_lower = query.lower()
    for ptype in allowed_types:
        for word in ptype.lower().replace("/", " ").replace("+", " ").split():
            if word and word in query_lower:
                return ptype
    return None

@app.post("/search")
async def search_properties(request: SearchRequest):
    try:
        filters = {}
        query_type = await classify_query(request.query)
        print(f"Query classified as: {query_type}")

        category = categorize_query(request.query)

        frontend_url = os.getenv("FRONTEND_BASE_URL", "https://rm-fe.perimattic.dev")

        if query_type == "property_search":
            try:
                filters = await query_to_filters(request.query)
                print(f"AI extracted filters: {filters}")
            except Exception as e:
                print(f"AI filter extraction error: {e}")
                filters = {}

            property_type = extract_property_type(request.query)
            if property_type and ("propertyType" not in filters or not filters["propertyType"]):
                filters["propertyType"] = property_type

            if not filters:
                filters = parse_query_to_filters(request.query)
                print(f"Regex extracted filters: {filters}")

            property_type = extract_property_type(request.query)
            if property_type and ("propertyType" not in filters or not filters["propertyType"]):
                filters["propertyType"] = property_type

            url = build_properties_url(filters)
            base_url = frontend_url + "/properties"

            if filters:
                property_exists = await check_property_exists(filters)
                if property_exists:
                    await store_answered_question_with_category(request.query, category)
                    return {
                        "status": True,
                        "properties_url": url,
                        "applied_filters": filters,
                        "category": category
                    }
                else:
                    return {
                        "status": False,
                        "properties_url": base_url,
                        "applied_filters": filters,
                        "answer": f"No property is fulfilling this criteria. You can check available properties on {frontend_url}",
                        "category": category
                    }
            else:
                query_type = "general_question"

        if query_type == "general_question":
            query = request.query.strip().replace("you", "APM Realty Makers").replace("Your", "APM Realty Makers'")

            kb_answer = await search_knowledge_base(query)
            if kb_answer:
                await store_answered_question_with_category(request.query, category)
                return {
                    "status": True,
                    "properties_url": frontend_url + "/properties",
                    "applied_filters": {},
                    "answer": kb_answer,
                    "category": category
                }
            
            answer = await get_general_answer(request.query)
            await store_answered_question_with_category(request.query, category)
            return {
                "status": True,
                "properties_url": frontend_url + "/properties",
                "applied_filters": {},
                "answer": answer,
                "category": category
            }

        kb_answer = await search_knowledge_base(request.query)
        if kb_answer:
            await store_answered_question_with_category(request.query, category)
            return {
                "status": True,
                "properties_url": frontend_url + "/properties",
                "applied_filters": {},
                "answer": kb_answer,
                "category": category
            }

        conn = await get_db_connection()
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT answer FROM unanswered_questions WHERE question=%s AND answered=1 LIMIT 1",
                (request.query,)
            )
            row = await cur.fetchone()
        conn.close()
        
        base_url = frontend_url + "/properties"
        if row and row.get("answer"):
            await store_answered_question_with_category(request.query, category)
            return {
                "status": True,
                "properties_url": base_url,
                "applied_filters": {},
                "answer": row["answer"],
                "category": category
            }
        
        await log_unanswered_question(request.query)
        return {
            "status": False,
            "properties_url": base_url,
            "applied_filters": {},
            "answer": "I couldn't find a relevant answer to your question. Your question has been logged for our team to review and respond to.",
            "category": category
        }
        
    except Exception as e:
        print(f"Search error: {e}")
        frontend_url = os.getenv("FRONTEND_BASE_URL", "https://rm-fe.perimattic.dev")
        base_url = frontend_url + "/properties"
        return {
            "status": False,
            "message": "Search error occurred.",
            "properties_url": base_url,
            "applied_filters": {},
            "category": "general"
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
async def get_suggested_questions(category: Optional[str] = None):
    """Get suggested questions, optionally filtered by category"""
    try:
        conn = await get_db_connection()
        async with conn.cursor(aiomysql.DictCursor) as cur:
            if category:
                await cur.execute("""
                    SELECT question, category, COUNT(*) as count 
                    FROM answered_questions 
                    WHERE category = %s
                    GROUP BY question, category
                    ORDER BY count DESC, MAX(created_at) DESC 
                    LIMIT 3
                """, (category,))
            else:
                await cur.execute("""
                    SELECT question, category, COUNT(*) as count 
                    FROM answered_questions 
                    GROUP BY question, category
                    ORDER BY count DESC, MAX(created_at) DESC 
                    LIMIT 3
                """)
            rows = await cur.fetchall()
        conn.close()
        return {"suggested_questions": rows, "category": category}
    except Exception as e:
        print(f"DB error (get_suggested_questions): {e}")
        return {"suggested_questions": [], "category": category}

@app.get("/suggested-questions/{category}")
async def get_suggested_questions_by_category(category: str):
    """Get suggested questions for a specific category"""
    return await get_suggested_questions(category)

@app.get("/categories")
async def get_categories():
    """Get all available service categories"""
    categories = [
        {
            "key": "property_management",
            "name": "Property Management for NRIs & HNIs",
            "description": "Smart property management services for overseas property owners"
        },
        {
            "key": "investment_advisory", 
            "name": "Real Estate Investment Advisory",
            "description": "Strategic investment guidance and financial consulting"
        },
        {
            "key": "buy_sell",
            "name": "Buy / Sell Properties", 
            "description": "Complete property transaction support"
        },
        {
            "key": "land_development",
            "name": "Integrated Land Development",
            "description": "Comprehensive land development solutions"
        },
        {
            "key": "general",
            "name": "General Inquiries",
            "description": "Other questions and general information"
        }
    ]
    return {"categories": categories}

@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "Realty Makers API", "status": "running", "embedding_service": embedding_service is not None}

@app.get("/index/info")
async def get_index_info():
    if not embedding_service:
        raise HTTPException(status_code=503, detail="Embedding service not configured")
    
    try:
        info = embedding_service.get_index_info()
        return {"success": True, "data": info}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/index/create")
async def create_index():
    if not embedding_service:
        raise HTTPException(status_code=503, detail="Embedding service not configured")
    
    try:
        result = embedding_service.create_index()
        if result["success"]:
            return {"success": True, "data": result}
        else:
            raise HTTPException(status_code=400, detail=result["message"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/index/delete")
async def delete_index():
    """Delete Pinecone index"""
    if not embedding_service:
        raise HTTPException(status_code=503, detail="Embedding service not configured")
    
    try:
        result = embedding_service.delete_index()
        if result["success"]:
            return {"success": True, "data": result}
        else:
            raise HTTPException(status_code=400, detail=result["message"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/embeddings/upsert")
async def upsert_embeddings(background_tasks: BackgroundTasks):
    if not embedding_service:
        raise HTTPException(status_code=503, detail="Embedding service not configured")
    
    global upsert_progress
    
    if upsert_progress["status"] == "processing":
        raise HTTPException(status_code=400, detail="Upsert already in progress")
    
    file_path = "/Users/partimajain/Desktop/Perimattic/Realty-Makers-AI/realty_makers.json"
    background_tasks.add_task(run_upsert_process, file_path, 100)
    
    return {
        "success": True,
        "message": "Upsert process started for realty_makers.json",
        "status": "processing"
    }
    
async def run_upsert_process(file_path: str, batch_size: int):
    global upsert_progress
    
    try:
        upsert_progress = {
            "status": "processing",
            "progress": 0,
            "message": "Starting upsert process...",
            "details": {}
        }
        
        upsert_progress["message"] = "Loading data..."
        upsert_progress["progress"] = 10
        load_result = embedding_service.load_data(file_path)
        
        if not load_result["success"]:
            raise Exception(load_result["message"])
        
        qa_data = load_result["data"]
        upsert_progress["details"]["loaded_count"] = len(qa_data)
        
        upsert_progress["message"] = "Generating embeddings..."
        upsert_progress["progress"] = 30
        embedding_result = embedding_service.process_embeddings(qa_data)
        
        if not embedding_result["success"]:
            raise Exception(embedding_result["message"])
        
        vectors = embedding_result["vectors"]
        upsert_progress["details"]["embeddings_generated"] = len(vectors)
        upsert_progress["details"]["failed_embeddings"] = embedding_result["failed_count"]
        
        upsert_progress["message"] = "Upserting vectors to Pinecone..."
        upsert_progress["progress"] = 70
        upsert_result = embedding_service.upsert_vectors(vectors, batch_size)
        
        if not upsert_result["success"]:
            raise Exception(upsert_result["message"])
        
        upsert_progress = {
            "status": "completed",
            "progress": 100,
            "message": "Upsert completed successfully",
            "details": {
                "loaded_count": len(qa_data),
                "embeddings_generated": len(vectors),
                "vectors_upserted": upsert_result["total_upserted"],
                "failed_embeddings": embedding_result["failed_count"],
                "failed_batches": len(upsert_result["failed_batches"])
            }
        }
        
    except Exception as e:
        upsert_progress = {
            "status": "failed",
            "progress": 0,
            "message": f"Upsert failed: {str(e)}",
            "details": {}
        }

@app.get("/embeddings/upsert/status")
async def get_upsert_status():
    return {"success": True, "data": upsert_progress}

@app.post("/embeddings/upsert/reset")
async def reset_upsert_status():
    global upsert_progress
    upsert_progress = {
        "status": "idle",
        "progress": 0,
        "message": "",
        "details": {}
    }
    return {"success": True, "message": "Upsert status reset"}

@app.post("/query")
async def query_embeddings(request: QueryRequest):
    if not embedding_service:
        raise HTTPException(status_code=503, detail="Embedding service not configured")
    
    try:
        query = request.query.strip().replace("you","APM Realty Makers")
        result = embedding_service.query_embeddings(
            query, 
            request.top_k, 
            request.score_threshold
        )
        if result["success"]:
            return {"success": True, "data": result}
        else:
            raise HTTPException(status_code=400, detail=result["message"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/query/best")
async def get_best_answer(request: dict):
    if not embedding_service:
        raise HTTPException(status_code=503, detail="Embedding service not configured")
    
    try:
        query = request.get("query")
        score_threshold = request.get("score_threshold", 0.6)
        
        if not query:
            raise HTTPException(status_code=400, detail="query is required")
        
        result = embedding_service.get_best_answer(query, score_threshold)
        
        if result:
            return {"success": True, "data": result}
        else:
            return {"success": False, "message": "No relevant answer found"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/pipeline/run")
async def run_complete_pipeline(background_tasks: BackgroundTasks):
    if not embedding_service:
        raise HTTPException(status_code=503, detail="Embedding service not configured")
    
    try:
        if upsert_progress["status"] == "processing":
            raise HTTPException(status_code=400, detail="Pipeline already running")
        
        file_path = "/Users/partimajain/Desktop/Perimattic/Realty-Makers-AI/realty_makers.json"
        background_tasks.add_task(run_complete_pipeline_task, file_path)
        
        return {
            "success": True,
            "message": "Complete pipeline started for realty_makers.json",
            "status": "processing"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

async def run_complete_pipeline_task(file_path: str):
    global upsert_progress
    
    try:
        upsert_progress = {
            "status": "processing",
            "progress": 0,
            "message": "Starting complete pipeline...",
            "details": {}
        }
        
        upsert_progress["message"] = "Creating/checking index..."
        upsert_progress["progress"] = 5
        index_result = embedding_service.create_index()
        
        await run_upsert_process(file_path, 100)
        
    except Exception as e:
        upsert_progress = {
            "status": "failed",
            "progress": 0,
            "message": f"Pipeline failed: {str(e)}",
            "details": {}
        }



