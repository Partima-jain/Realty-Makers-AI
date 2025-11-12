import json
import os
from typing import List, Dict, Any, Optional
from pinecone import Pinecone, ServerlessSpec
import openai
from tqdm import tqdm
import time

class EmbeddingService:
    def __init__(self, pinecone_api_key: str, openai_api_key: str, index_name: str = "realty-makers-qa"):
        """Initialize the embedding service"""
        self.pc = Pinecone(api_key=pinecone_api_key)
        self.openai_client = openai.OpenAI(api_key=openai_api_key)
        self.index_name = index_name
        self.embedding_model = "text-embedding-3-small"
        self.dimension = 1536
        
    def get_index_info(self) -> Dict[str, Any]:
        """Get information about the index"""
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
        """Create Pinecone index"""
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
        """Delete Pinecone index"""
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
        """Generate embedding for text"""
        try:
            response = self.openai_client.embeddings.create(
                input=text,
                model=self.embedding_model
            )
            return response.data[0].embedding
        except Exception as e:
            raise Exception(f"Failed to generate embedding: {str(e)}")
    
    def load_data(self, file_path: str) -> Dict[str, Any]:
        """Load Q&A data from JSON file"""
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
            
            for i, qa_item in enumerate(tqdm(qa_data, desc="Generating embeddings")):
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
            
            for i in tqdm(range(0, len(vectors), batch_size), desc="Upserting vectors"):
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
    
    def query_embeddings(self, query: str, top_k: int = 3, score_threshold: float = 0.7) -> Dict[str, Any]:
        try:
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
    
    def get_best_answer(self, query: str, score_threshold: float = 0.6) -> Optional[Dict[str, Any]]:
        result = self.query_embeddings(query, top_k=1, score_threshold=score_threshold)
        if result["success"] and result["results"]:
            return result["results"][0]
        return None
