# Realty-Makers-AI

## Overview

Realty-Makers-AI is a FastAPI-based backend for semantic property search using OpenAI embeddings and Pinecone vector database. It supports property indexing, semantic search, unanswered question logging, answering, and suggested questions.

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
**Description:** Semantic property search  
**Request Body:**
```json
{
  "query": "show me commercial properties in bangalore"
}
```
**Response:**
```json
{
  "status": true,
  "results": [
    {
      "id": "5",
      "property_title": "A.Q.Z. Real Estate",
      "url": "https://rm-fe.perimattic.dev/property/5/a.q.z.-real-estate",
      "description": "Detailed attractive description...",
      "similarity_score": 0.8123
    }
  ]
}
```

### 2. `/reindex` (POST)
**Description:** Re-index all properties from the database into Pinecone  
**Response:**  
```json
{ "status": "reindexed", "count": 25 }
```

### 3. `/add-property/{property_id}` (POST)
**Description:** Add or update a single property in Pinecone  
**Response:**  
```json
{ "status": "vector added", "id": 5 }
```

### 4. `/unanswered-questions` (GET)
**Description:** Get all unanswered questions (visible to admin)  
**Response:**  
```json
{ "questions": [ { "id": 1, "question": "...", "answered": 0, "answer": "..." } ] }
```

### 5. `/answer-unanswered` (POST)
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

### 6. `/hide-unanswered-question/{question_id}` (POST)
**Description:** Hide an unanswered question from admin view (does not delete from DB)  
**Response:**  
```json
{ "status": "success", "id": 1 }
```

### 7. `/suggested-questions` (GET)
**Description:** Get the 3 most asked questions (suggested for users)  
**Response:**  
```json
{ "suggested_questions": [ { "question": "...", "count": 5 }, ... ] }
```

### 8. `/store-answered-question` (POST)
**Description:** Store a question and its answer in the answered questions table  
**Request Body:**
```json
{
  "question": "What is the price of 2 BHK in Bangalore?",
  "answer": "The price of 2 BHK in Bangalore starts from..."
}
```
**Response:**  
```json
{ "status": "success" }
```

---

## Notes

- All property search is semantic and uses OpenAI embeddings + Pinecone vector similarity.
- Unanswered queries are logged and can be answered later via `/answer-unanswered`.
- If a previously answered question is asked again, its answer is returned directly.
- Suggested questions are shown to users based on most asked questions.
- Make sure your Pinecone index dimension matches the embedding model (1536 for `text-embedding-ada-002`).
- For production, secure your `.env` and API keys.

---