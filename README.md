# Realty-Makers-AI

## Overview

Realty-Makers-AI is a FastAPI-based backend for property search that understands natural language queries and converts them into accurate property filters and URLs for your frontend.  
It supports property indexing, filter extraction (AI + fallback), unanswered question logging, admin answering, and suggested questions.

---

## How to Run

1. **Clone the repository**
2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```
3. **Set up `.env` file**  
   Copy `.env.example` to `.env` and fill in all required values (see below).
4. **Start the server**
   ```bash
   uvicorn main:app --host 0.0.0.0 --port 8000 --reload
   ```
   - Default host: `0.0.0.0`
   - Default port: `8000`

---

## Required Environment Variables

| Variable             | Description                                 |
|----------------------|---------------------------------------------|
| DB_HOST              | MySQL database host                         |
| DB_USER              | MySQL username                              |
| DB_PASSWORD          | MySQL password                              |
| DB_DATABASE          | MySQL database name                         |
| DB_PORT              | MySQL port (default: 3306)                  |
| FRONTEND_BASE_URL    | Frontend base URL for property links        |
| PINECONE_API_KEY     | Pinecone API key                            |
| PINECONE_ENV         | Pinecone region (e.g. `us-east-1`)          |
| PINECONE_INDEX       | Pinecone index name                         |
| OPENAI_API_KEY       | OpenAI API key                              |

---

## API Endpoints

### 1. `/search` (POST)
**Description:**  
Converts a natural language query into property filters and returns a frontend URL with those filters applied.  
If no filters can be extracted, logs the question as unanswered and returns the base URL.

**Request Body:**
```json
{
  "query": "Show me 3 BHK flats in Bangalore under 1 crore"
}
```
**Response (filters found):**
```json
{
  "status": true,
  "results": [],
  "properties_url": "https://rm-fe.perimattic.dev/properties?category=Residential&propertyType=Flat/apartment&configuration=3+BHK&minPrice=0&maxPrice=10000000&searchQuery=Bangalore",
  "applied_filters": {
    "category": "Residential",
    "propertyType": "Flat/apartment",
    "configuration": "3 BHK",
    "maxPrice": 10000000,
    "searchQuery": "Bangalore"
  }
}
```
**Response (no filters found):**
```json
{
  "status": false,
  "results": [],
  "properties_url": "https://rm-fe.perimattic.dev/properties",
  "applied_filters": {},
  "message": "No relevant filters could be extracted from your query. Your question has been logged for review."
}
```
**If a previous answer exists for the same question:**
```json
{
  "status": true,
  "results": [],
  "properties_url": "https://rm-fe.perimattic.dev/properties",
  "applied_filters": {},
  "answer": "Your custom answer here."
}
```

### 2. `/unanswered-questions` (GET)
**Description:** Get all unanswered questions (visible to admin)  
**Response:**  
```json
{ "questions": [ { "id": 1, "question": "...", "answered": 0, "answer": "..." } ] }
```

### 3. `/answer-unanswered` (POST)
**Description:** Upsert an answer for an unanswered question  
**Request Body:**
```json
{
  "question_id": 1,
  "answer": "This is the answer to the question."
}
```
**Response:**  
```json
{ "status": "success", "id": 1 }
```

### 4. `/hide-unanswered-question/{question_id}` (POST)
**Description:** Hide an unanswered question from admin view (does not delete from DB)  
**Response:**  
```json
{ "status": "success", "id": 1 }
```

### 5. `/suggested-questions` (GET)
**Description:** Get the 3 most asked questions (suggested for users)  
**Response:**  
```json
{ "suggested_questions": [ { "question": "...", "count": 5 }, ... ] }
```

---

## Notes

- The `/search` endpoint uses OpenAI for robust filter extraction, with a regex fallback if AI is unavailable.
- If no filters are found, the query is logged as unanswered for admin review.
- If a question is answered by admin, the same answer is returned for future identical queries.
- Suggested questions are shown to users based on most asked questions.
- Make sure your Pinecone index dimension matches the embedding model (1536 for `text-embedding-ada-002`).
- For production, secure your `.env` and API keys.

---