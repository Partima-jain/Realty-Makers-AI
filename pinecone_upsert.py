import json
import os
from typing import List, Dict, Any
from pinecone import Pinecone, ServerlessSpec
import openai
import numpy as np
from tqdm import tqdm

class RealtyMakersUpsert:
    def __init__(self, pinecone_api_key: str, openai_api_key: str, index_name: str = "realty-makers-qa"):
       
        self.pc = Pinecone(api_key=pinecone_api_key)
        self.index_name = index_name
        self.openai_client = openai.OpenAI(api_key=openai_api_key)
        self.embedding_model = "text-embedding-3-small"
        self.dimension = 1536
        
    def create_index_if_not_exists(self):
        if self.index_name not in [index.name for index in self.pc.list_indexes()]:
            self.pc.create_index(
                name=self.index_name,
                dimension=self.dimension,
                metric='cosine',
                spec=ServerlessSpec(
                    cloud='aws',
                    region='us-east-1'
                )
            )
            print(f"Created index: {self.index_name}")
        else:
            print(f"Index {self.index_name} already exists")
            
    def load_qa_data(self, file_path: str) -> List[Dict[str, Any]]:
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def generate_embedding(self, text: str) -> List[float]:
        try:
            response = self.openai_client.embeddings.create(
                input=text,
                model=self.embedding_model
            )
            return response.data[0].embedding
        except Exception as e:
            print(f"Error generating embedding: {e}")
            raise
    
    def prepare_vectors(self, qa_data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    
        vectors = []
        
        print("Generating embeddings using OpenAI text-embedding-3-small...")
        for i, qa_item in enumerate(tqdm(qa_data)):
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
                    'embedding_model': self.embedding_model
                }
            }
            vectors.append(vector)
            
        return vectors
    
    def upsert_data(self, vectors: List[Dict[str, Any]], batch_size: int = 100):
        index = self.pc.Index(self.index_name)
        
        print(f"Upserting {len(vectors)} vectors to Pinecone...")
        for i in tqdm(range(0, len(vectors), batch_size)):
            batch = vectors[i:i + batch_size]
            index.upsert(vectors=batch)
            
        print("Upsert completed successfully!")
        
    def run_upsert(self, json_file_path: str):
        self.create_index_if_not_exists()
        
        qa_data = self.load_qa_data(json_file_path)
        print(f"Loaded {len(qa_data)} Q&A pairs")
        
        vectors = self.prepare_vectors(qa_data)
        
        self.upsert_data(vectors)
        
        index = self.pc.Index(self.index_name)
        stats = index.describe_index_stats()
        print(f"Index stats: {stats}")

def main():
    PINECONE_API_KEY = os.getenv('PINECONE_API_KEY')
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
    
    if not PINECONE_API_KEY:
        raise ValueError("Please set PINECONE_API_KEY environment variable")
    if not OPENAI_API_KEY:
        raise ValueError("Please set OPENAI_API_KEY environment variable")
    
    JSON_FILE_PATH = '/Users/partimajain/Desktop/Perimattic/Realty-Makers-AI/realty_makers.json'
    INDEX_NAME = 'realty-makers-qa'
    
    upserter = RealtyMakersUpsert(PINECONE_API_KEY, OPENAI_API_KEY, INDEX_NAME)
    
    upserter.run_upsert(JSON_FILE_PATH)

if __name__ == "__main__":
    main()
