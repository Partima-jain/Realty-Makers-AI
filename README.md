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
Handles three types of queries:
- **Property search:** If the query is related to property search, extracts filters and returns a property URL if matching properties exist.
- **General question:** If the query is a general question (e.g. "What is the weather in Bangalore?"), uses GPT to answer.
- **Unanswerable:** If the query is too specific, wrong, or cannot be answered, checks for an admin answer or logs as unanswered.

**Request Body:**
```json
{
  "query": "3 BHK flat in Bangalore"
}
```
**Response (property search, matching properties found):**
```json
{
  "status": true,
  "properties_url": "https://rm-fe.perimattic.dev/properties?propertyType=Flat&configuration=3%20BHK&searchQuery=Bangalore",
  "applied_filters": {
    "propertyType": "Flat",
    "configuration": "3 BHK",
    "location": "Bangalore"
  }
}
```
**Response (property search, no matching properties):**
```json
{
  "status": false,
  "properties_url": "https://rm-fe.perimattic.dev/properties",
  "applied_filters": {
    "propertyType": "Flat",
    "configuration": "3 BHK",
    "location": "Bangalore"
  },
  "answer": "No property is fulfilling this criteria. You can check available properties on https://rm-fe.perimattic.dev"
}
```
**Response (general question):**
```json
{
  "status": true,
  "properties_url": "https://rm-fe.perimattic.dev/properties",
  "applied_filters": {},
  "answer": "Bangalore is a city in southern India known for its pleasant weather and IT industry."
}
```
**Response (unanswerable):**
```json
{
  "status": false,
  "properties_url": "https://rm-fe.perimattic.dev/properties",
  "applied_filters": {},
  "answer": "No relevant properties found. Your question has been logged for our team to review."
}
```

### 2. `/health` (GET)
Returns a simple health check response:
```json
{ "status": "healthy" }
```

### 3. `/unanswered-questions` (GET)
Get all unanswered questions (visible to admin).

### 4. `/answer-unanswered` (POST)
Upsert an answer for an unanswered question.

### 5. `/hide-unanswered-question/{question_id}` (POST)
Hide an unanswered question from admin view (does not delete from DB).

### 6. `/suggested-questions` (GET)
Get the 3 most asked questions (suggested for users).

---

## Notes

- The `/search` endpoint uses OpenAI for robust filter extraction, with a regex fallback if AI is unavailable.
- General questions are answered using GPT.
- If no filters are found and the question is not answerable, it is logged for admin review.
- If a question is answered by admin, the same answer is returned for future identical queries.
- Suggested questions are shown to users based on most asked questions.
- Make sure your Pinecone index dimension matches the embedding model (1536 for `text-embedding-ada-002`).
- For production, secure your `.env` and API keys.

---