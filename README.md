# Realty-Makers-AI

## Overview

Realty-Makers-AI is a FastAPI backend for property search and knowledge base Q&A for APM Realty Makers.  
It supports natural language property search, category-based suggested questions, Pinecone-powered semantic Q&A, unanswered question logging, and admin answering.

---

## Features

- **Property Search:** Converts user queries into property filters and returns frontend URLs.
- **Knowledge Base Q&A:** Uses Pinecone vector DB for semantic answers to company/service questions.
- **Category-based Suggestions:** Suggests most asked questions per service category.
- **Unanswered Logging:** Logs unanswerable questions for admin review.
- **Admin Answering:** Allows admin to answer and hide unanswered questions.
- **OpenAI Fallback:** Uses GPT for general questions not in the knowledge base.

---

## Service Categories

- Property Management for NRIs & HNIs
- Real Estate Investment Advisory
- Buy / Sell Properties
- Integrated Land Development
- General Inquiries

---

## Required Environment Variables

Create a `.env` file in the project root with the following variables:

```
DB_HOST=your_mysql_host
DB_USER=your_mysql_user
DB_PASSWORD=your_mysql_password
DB_DATABASE=your_mysql_db
DB_PORT=3306

FRONTEND_BASE_URL=https://rm-fe.perimattic.dev

OPENAI_API_KEY=your_openai_api_key
PINECONE_API_KEY=your_pinecone_api_key
PINECONE_INDEX_NAME=realty-makers-qa
PINECONE_CLOUD=aws
PINECONE_REGION=us-east-1
```

---

## How to Run

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```
2. **Set up `.env` file**  
   Copy `.env.example` to `.env` and fill in all required values as shown above.
3. **Run database migration**
   ```bash
   mysql -u <user> -p <database> < add_category_column.sql
   ```
4. **Start the server**
   ```bash
   uvicorn main:app --host 0.0.0.0 --port 8000 --reload
   ```

---

## API Endpoints

### `/search` (POST)
Handles property search, knowledge base Q&A, and fallback to GPT.

**Request:**
```json
{
  "query": "What services do you provide?",
  "category": "property_management" // optional
}
```

**Response (property search):**
```json
{
  "status": true,
  "properties_url": "https://rm-fe.perimattic.dev/properties?propertyType=Flat&configuration=3%20BHK&location=Bangalore",
  "applied_filters": { ... },
  "category": "buy_sell"
}
```

**Response (knowledge base):**
```json
{
  "status": true,
  "properties_url": "https://rm-fe.perimattic.dev/properties",
  "applied_filters": {},
  "answer": "We provide Smart Property Management for NRIs/HNIs...",
  "category": "property_management"
}
```

**Response (GPT fallback):**
```json
{
  "status": true,
  "properties_url": "https://rm-fe.perimattic.dev/properties",
  "applied_filters": {},
  "answer": "The capital of France is Paris.",
  "category": "general"
}
```

**Response (unanswerable):**
```json
{
  "status": false,
  "properties_url": "https://rm-fe.perimattic.dev/properties",
  "applied_filters": {},
  "answer": "I couldn't find a relevant answer to your question. Your question has been logged for our team to review and respond to.",
  "category": "general"
}
```

---

### `/suggested-questions` (GET)
Get most asked questions, optionally filtered by category.

**Request:**
- `/suggested-questions?category=property_management`
- `/suggested-questions/buy_sell`

**Response:**
```json
{
  "suggested_questions": [
    {"question": "...", "category": "property_management", "count": 15}
  ],
  "category": "property_management"
}
```

---

### `/categories` (GET)
Get all available service categories.

**Response:**
```json
{
  "categories": [
    {"key": "property_management", "name": "...", "description": "..."},
    {"key": "investment_advisory", ...},
    {"key": "buy_sell", ...},
    {"key": "land_development", ...},
    {"key": "general", ...}
  ]
}
```

---

### `/unanswered-questions` (GET)
Get all unanswered questions for admin.

### `/answer-unanswered` (POST)
Upsert an answer for an unanswered question.

### `/hide-unanswered-question/{question_id}` (POST)
Hide an unanswered question from admin view.

---

### `/embeddings/upsert` (POST)
Upsert Q&A data to Pinecone (background task).

### `/query` (POST)
Query Pinecone knowledge base.

### `/query/best` (POST)
Get best matching answer from Pinecone.

---

## Database Migration

To add the `category` column to `answered_questions`:
```sql
ALTER TABLE answered_questions 
ADD COLUMN category VARCHAR(50) DEFAULT 'general' NOT NULL;

CREATE INDEX idx_answered_questions_category ON answered_questions(category);
```

---

## Notes

- All knowledge base queries are transformed for semantic matching ("you" → "APM Realty Makers").
- All answers are transformed for natural language ("APM Realty Makers" → "We"/"Our").
- Only falls back to OpenAI if Pinecone does not return a relevant answer.
- Suggested questions are category-aware.
- All property URLs are clean and properly encoded.

---