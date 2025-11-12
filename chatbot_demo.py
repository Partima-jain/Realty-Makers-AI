import os
from query_engine import RealtyMakersQuery
from dotenv import load_dotenv

load_dotenv()

class RealtyMakersChatbot:
    def __init__(self):
        pinecone_api_key = os.getenv('PINECONE_API_KEY')
        openai_api_key = os.getenv('OPENAI_API_KEY')
        
        if not pinecone_api_key:
            raise ValueError("Please set PINECONE_API_KEY in .env file")
        if not openai_api_key:
            raise ValueError("Please set OPENAI_API_KEY in .env file")
        
        self.query_engine = RealtyMakersQuery(pinecone_api_key, openai_api_key)
        print("🏠 APM Realty Makers Chatbot initialized!")
        print("Ask me anything about our services, or type 'quit' to exit.\n")
    
    def get_response(self, user_question: str) -> str:
        result = self.query_engine.get_best_answer(user_question)
        
        if result:
            confidence = result['similarity_score']
            answer = result['answer']
            
            if confidence > 0.8:
                return f"{answer}"
            elif confidence > 0.6:
                return f"Based on similar queries: {answer}\n\n(Confidence: {confidence:.2%})"
            else:
                return f"I found a potentially related answer: {answer}\n\n(Low confidence: {confidence:.2%})\n\nCould you rephrase your question?"
        else:
            return "I couldn't find a relevant answer to your question. Please contact us at +91 910 009 6681 or info@apmrealtymakers.com for personalized assistance."

    def run(self):
        while True:
            try:
                user_input = input("You: ").strip()
                
                if user_input.lower() in ['quit', 'exit', 'bye']:
                    print("Thank you for using APM Realty Makers chatbot! Have a great day!")
                    break
                
                if not user_input:
                    print("Please enter a question or type 'quit' to exit.\n")
                    continue
                
                response = self.get_response(user_input)
                print(f"APM Assistant: {response}\n")

            except KeyboardInterrupt:
                print("\n\nGoodbye!")
                break
            except Exception as e:
                print(f"Error: {e}\n")

def main():
    try:
        chatbot = RealtyMakersChatbot()
        chatbot.run()
    except Exception as e:
        print(f"Failed to initialize chatbot: {e}")
        print("Please ensure you have set up both PINECONE_API_KEY and OPENAI_API_KEY in .env file")

if __name__ == "__main__":
    main()
