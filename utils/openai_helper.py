import asyncio
import json
import time
import random
from openai import OpenAI
from typing import List, Dict, Any
import os
from dotenv import load_dotenv
load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
EMBEDDING_MODEL = "text-embedding-ada-002"

def get_embedding(text: str, retries: int = 3) -> List[float]:
    text = (text or "").strip()
    if not text:
        return []
    for attempt in range(retries):
        try:
            resp = client.embeddings.create(
                model=EMBEDDING_MODEL,
                input=text
            )
            return resp.data[0].embedding
        except Exception as e:
            if attempt < retries - 1:
                wait = 2 ** attempt + random.random()
                print(f"Embedding error: {e}. Retrying in {wait:.1f}s...")
                time.sleep(wait)
            else:
                raise

async def batch_verify_and_describe_properties(query: str, properties: List[Dict]) -> List[Dict]:
    if not properties:
        return []
    
    property_list = []
    for prop in properties:
        meta = prop.get("metadata", {})
        property_list.append({
            "id": prop.get("id", ""),
            "title": meta.get("property_title", ""),
            "description": meta.get("description", "")[:800]
        })
    
    prompt = f"""
    User Query: "{query}"
    
    Properties to evaluate:
    {chr(10).join([f"ID: {p['id']}, Title: {p['title']}, Details: {p['description']}" for p in property_list])}

    IMPORTANT: For each property, determine if it's relevant to the user's query. Pay STRICT attention to:
    1. Location matches (if user specifies any location, include properties from that city or nearby location only)
    2. Property type (commercial, residential, etc.)
    3. Other specific requirements mentioned
    
    If relevant, provide a detailed and attractive description highlighting the property's key features, amenities, location advantages, and unique selling points. Make it engaging and informative.

    Return ONLY a valid JSON array with no additional text or explanation:
    [
        {{"id": "123", "title": "Property Title", "description": "Detailed attractive description highlighting key features, amenities, and unique qualities that make this property stand out"}},
        {{"id": "456", "title": "Another Property", "description": "Another detailed description with specific features, benefits, and selling points"}}
    ]
    
    Only include properties that are relevant to the query and match the location requirement. If no properties are relevant, return: []
    """
    
    try:
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a professional real estate marketing assistant. Create compelling, One Line property descriptions that highlight unique features, amenities, location benefits, and value propositions. Return ONLY valid JSON array with no additional text, explanations, or markdown formatting."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=800,
            temperature=0.6,
        )
        
        result_text = response.choices[0].message.content.strip()
        
        if result_text.startswith("```json"):
            result_text = result_text[7:]
        if result_text.endswith("```"):
            result_text = result_text[:-3]
        result_text = result_text.strip()
        
        print(f"OpenAI response: {result_text[:200]}...")
        
        if not result_text or result_text == "":
            return []
        
        try:
            return json.loads(result_text)
        except json.JSONDecodeError as json_error:
            print(f"JSON decode error: {json_error}, Response was: {result_text}")
            return []
            
    except Exception as e:
        print(f"Batch OpenAI processing error: {e}")
        return []
