import os
from typing import List, Dict, Any, Optional
from pinecone import Pinecone
import openai

class RealtyMakersQuery:
    def __init__(self, pinecone_api_key: str, openai_api_key: str, index_name: str = "realty-makers-qa"):
        
        self.pc = Pinecone(api_key=pinecone_api_key)
        self.index_name = index_name
        self.index = self.pc.Index(index_name)
        self.openai_client = openai.OpenAI(api_key=openai_api_key)
        self.embedding_model = "text-embedding-3-small"
        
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
        
    def query_similar(self, question: str, top_k: int = 3, score_threshold: float = 0.7) -> List[Dict[str, Any]]:
        
        query_embedding = self.generate_embedding(question)
        
        results = self.index.query(
            vector=query_embedding,
            top_k=top_k,
            include_metadata=True,
            include_values=False
        )
        
        relevant_results = []
        for match in results['matches']:
            if match['score'] >= score_threshold:
                result = {
                    'question': match['metadata']['question'],
                    'answer': match['metadata']['answer'],
                    'similarity_score': match['score'],
                    'id': match['id']
                }
                relevant_results.append(result)
        
        return relevant_results
    
    def get_best_answer(self, question: str) -> Optional[Dict[str, Any]]:
        
        results = self.query_similar(question, top_k=1, score_threshold=0.6)
        return results[0] if results else None
    
    def search_by_keywords(self, keywords: List[str], top_k: int = 5) -> List[Dict[str, Any]]:
        
        query_text = " ".join(keywords)
        return self.query_similar(query_text, top_k=top_k, score_threshold=0.5)
    
    def get_index_stats(self) -> Dict[str, Any]:
        return self.index.describe_index_stats()

def main():
    PINECONE_API_KEY = os.getenv('PINECONE_API_KEY')
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
    
    if not PINECONE_API_KEY:
        raise ValueError("Please set PINECONE_API_KEY environment variable")
    if not OPENAI_API_KEY:
        raise ValueError("Please set OPENAI_API_KEY environment variable")
    
    INDEX_NAME = 'realty-makers-qa'
    
    query_engine = RealtyMakersQuery(PINECONE_API_KEY, OPENAI_API_KEY, INDEX_NAME)
    
    test_questions = [
        "What is APM Realty Makers?",
        "How much does property management cost?",
        "Do you provide services for NRIs?",
        "What are your office hours?",
        "How can I contact you?"
    ]
    
    
    for question in test_questions:
        print(f"Question: {question}")
        
        best_result = query_engine.get_best_answer(question)
        if best_result:
            print(f"Answer: {best_result['answer']}")
            print(f"Similarity Score: {best_result['similarity_score']:.3f}")
        else:
            print("No relevant answer found")
        
        print("-" * 80)
    
    stats = query_engine.get_index_stats()
    print(f"\nIndex Statistics: {stats}")

if __name__ == "__main__":
    main()
