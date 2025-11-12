from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import os
import json
import tempfile
from embedding_service import EmbeddingService
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Realty Makers Embedding API", version="1.0.0")

embedding_service = EmbeddingService(
    pinecone_api_key=os.getenv("PINECONE_API_KEY"),
    openai_api_key=os.getenv("OPENAI_API_KEY"),
    index_name=os.getenv("PINECONE_INDEX_NAME", "realty-makers-qa")
)

upsert_progress = {
    "status": "idle",
    "progress": 0,
    "message": "",
    "details": {}
}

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

@app.get("/")
async def root():
    return {"message": "Realty Makers Embedding API", "status": "running"}

@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "embedding-api"}

@app.get("/index/info")
async def get_index_info():
    try:
        info = embedding_service.get_index_info()
        return {"success": True, "data": info}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/index/create")
async def create_index():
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
    try:
        result = embedding_service.delete_index()
        if result["success"]:
            return {"success": True, "data": result}
        else:
            raise HTTPException(status_code=400, detail=result["message"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/data/load")
async def load_data(request: dict):
    try:
        file_path = request.get("file_path")
        if not file_path:
            raise HTTPException(status_code=400, detail="file_path is required")
        
        result = embedding_service.load_data(file_path)
        if result["success"]:
            return {"success": True, "data": result}
        else:
            raise HTTPException(status_code=400, detail=result["message"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/data/upload")
async def upload_data(file: UploadFile = File(...)):
    try:
        if not file.filename.endswith('.json'):
            raise HTTPException(status_code=400, detail="Only JSON files are allowed")
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.json') as tmp_file:
            content = await file.read()
            tmp_file.write(content)
            tmp_file_path = tmp_file.name
        
        result = embedding_service.load_data(tmp_file_path)
        
        os.unlink(tmp_file_path)
        
        if result["success"]:
            return {"success": True, "data": result}
        else:
            raise HTTPException(status_code=400, detail=result["message"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/embeddings/generate")
async def generate_embeddings(qa_data: List[Dict[str, Any]]):
    try:
        result = embedding_service.process_embeddings(qa_data)
        if result["success"]:
            return {"success": True, "data": result}
        else:
            raise HTTPException(status_code=400, detail=result["message"])
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/embeddings/upsert")
async def upsert_embeddings(background_tasks: BackgroundTasks, request: UpsertRequest):
    global upsert_progress
    
    if upsert_progress["status"] == "processing":
        raise HTTPException(status_code=400, detail="Upsert already in progress")
    
    background_tasks.add_task(run_upsert_process, request.file_path, request.batch_size)
    
    return {
        "success": True,
        "message": "Upsert process started",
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
    try:
        result = embedding_service.query_embeddings(
            request.query, 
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
async def run_complete_pipeline(background_tasks: BackgroundTasks, file_path: str):
    try:
        if upsert_progress["status"] == "processing":
            raise HTTPException(status_code=400, detail="Pipeline already running")
        
        background_tasks.add_task(run_complete_pipeline_task, file_path)
        
        return {
            "success": True,
            "message": "Complete pipeline started",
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

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
