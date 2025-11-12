# Realty-Makers-AI

## Overview

Realty-Makers-AI is a FastAPI-based backend for property search that understands natural language queries and converts them into accurate property filters and URLs for your frontend.  
It supports property indexing, filter extraction (AI + fallback), unanswered question logging, admin answering, and suggested questions.

It also includes a comprehensive **Embedding API** for managing Pinecone vector database operations with OpenAI embeddings.

---

## How to Run

### Main Application
1. **Clone the repository**
2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```
3. **Set up `.env` file**  
   Copy `.env.example` to `.env` and fill in all required values (see below).
4. **Start the main server**
   ```bash
   uvicorn main:app --host 0.0.0.0 --port 8000 --reload
   ```

### Embedding API
1. **Start the embedding API server**
   ```bash
   uvicorn embedding_api:app --host 0.0.0.0 --port 8001 --reload
   ```
   - Main API: `http://localhost:8000`
   - Embedding API: `http://localhost:8001`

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
| OPENAI_API_KEY       | OpenAI API key                              |
| PINECONE_API_KEY     | Pinecone API key                            |
| PINECONE_INDEX_NAME  | Pinecone index name (optional)              |

---

## Embedding API Process Flow

### 1. Complete Pipeline (Recommended)
```bash
POST /pipeline/run?file_path=/path/to/realty_makers.json
```
This runs the complete process:
- Creates Pinecone index (if needed)
- Loads Q&A data
- Generates OpenAI embeddings  
- Upserts vectors to Pinecone

### 2. Step-by-Step Process

#### Step 1: Index Management
```bash
# Get index information
GET /index/info

# Create index
POST /index/create

# Delete index (if needed)
DELETE /index/delete
```

#### Step 2: Data Loading
```bash
# Load from file path
POST /data/load
{
  "file_path": "/path/to/realty_makers.json"
}

# Or upload file directly
POST /data/upload
# Upload JSON file
```

#### Step 3: Generate Embeddings
```bash
POST /embeddings/generate
# Send Q&A data array
```

#### Step 4: Upsert to Pinecone
```bash
POST /embeddings/upsert
{
  "file_path": "/path/to/realty_makers.json",
  "batch_size": 100
}
```

#### Step 5: Monitor Progress
```bash
# Check upsert status
GET /embeddings/upsert/status

# Reset status
POST /embeddings/upsert/reset
```

### 3. Query Operations
```bash
# Query embeddings
POST /query
{
  "query": "What services do you offer?",
  "top_k": 3,
  "score_threshold": 0.7
}

# Get best answer
POST /query/best
{
  "query": "What is APM Realty Makers?",
  "score_threshold": 0.6
}
```

---

## Embedding API Endpoints

### Index Management
- `GET /index/info` - Get index information and stats
- `POST /index/create` - Create Pinecone index
- `DELETE /index/delete` - Delete Pinecone index

### Data Operations  
- `POST /data/load` - Load Q&A data from file path
- `POST /data/upload` - Upload JSON file with Q&A data
- `POST /embeddings/generate` - Generate embeddings for data
- `POST /embeddings/upsert` - Upsert vectors to Pinecone (background task)

### Pipeline Operations
- `POST /pipeline/run` - Run complete pipeline (background task)
- `GET /embeddings/upsert/status` - Get upsert progress status
- `POST /embeddings/upsert/reset` - Reset upsert status

### Query Operations
- `POST /query` - Query embeddings with filters
- `POST /query/best` - Get single best answer
- `GET /health` - Health check

---

## Main API Endpoints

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

## Process Monitoring

The embedding upsert process provides real-time status updates:

```json
{
  "status": "processing",
  "progress": 70,
  "message": "Upserting vectors to Pinecone...",
  "details": {
    "loaded_count": 160,
    "embeddings_generated": 158,
    "failed_embeddings": 2
  }
}
```

Status values:
- `idle` - No process running
- `processing` - Upsert in progress  
- `completed` - Successfully completed
- `failed` - Process failed

---

## Usage Examples

### Complete Pipeline
```bash
curl -X POST "http://localhost:8001/pipeline/run?file_path=/Users/partimajain/Desktop/Perimattic/Realty-Makers-AI/realty_makers.json"
```

### Query Best Answer
```bash
curl -X POST "http://localhost:8001/query/best" \
  -H "Content-Type: application/json" \
  -d '{"query": "What is APM Realty Makers?"}'
```

### Check Progress
```bash
curl -X GET "http://localhost:8001/embeddings/upsert/status"
```

---

## Cost Considerations

OpenAI text-embedding-3-small pricing:
- $0.00002 per 1K tokens
- Estimated cost for 160 Q&A pairs: ~$0.01-0.02

---

## Notes

- The `/search` endpoint uses OpenAI for robust filter extraction, with a regex fallback if AI is unavailable.
- All embedding operations use OpenAI's text-embedding-3-small model (1536 dimensions)
- Upsert operations run as background tasks to prevent API timeouts
- Progress monitoring allows real-time tracking of long-running operations
- For production, secure your `.env` and API keys.