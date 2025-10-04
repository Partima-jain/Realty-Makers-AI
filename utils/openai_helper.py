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


async def query_to_filters(query: str) -> dict:
    """
    Use OpenAI to extract all possible filters for the /properties URL from a natural language query.
    """
    filter_keys = [
        "category", "propertyType", "configuration", "constructionStatus", "furnishing",
        "moreFilters", "saleType", "amenities", "minPrice", "maxPrice", "budget"
    ]
    example_url = (
        "https://rm-fe.perimattic.dev/properties?"
        "category=Residential,Commercial&"
        "propertyType=Flat/apartment,Commercial Office Space,Plot/land,Independent House,Warehouse/ Godown,Villa&"
        "configuration=3 BHK,2 BHK,1 BHK,4 BHK&"
        "constructionStatus=Ready To Move,Under Construction&"
        "furnishing=Furnished,Semi Furnished,Unfurnished&"
        "moreFilters=New Property,Resale&"
        "saleType=Sale,Joint Development,Lease&"
        "amenities=Clubhouse,Fire Safety,Garden,Gym,Play Area,Security&"
        "minPrice=12000000&maxPrice=13000000"
    )
    prompt = f"""
You are a property search assistant. Given a user query, extract all relevant filters for the following property search URL:

{example_url}

The possible filter keys are: {', '.join(filter_keys)} and location (for city/locality search).
- category: Residential, Commercial
- propertyType: Flat/apartment, Commercial Office Space, Plot/land, Independent House, Warehouse/ Godown, Villa
- configuration: 1 BHK, 2 BHK, 3 BHK, 4 BHK, etc.
- constructionStatus: Ready To Move, Under Construction
- furnishing: Furnished, Semi Furnished, Unfurnished
- moreFilters: New Property, Resale
- saleType: Sale, Joint Development, Lease
- amenities: Clubhouse, Fire Safety, Garden, Gym, Play Area, Security, etc.
- minPrice, maxPrice: in INR (integer, no commas)
- budget: human readable (optional)
- location: city or locality name (if user mentions a place, city, or area, extract as "location")

Given this user query: "{query}"

IMPORTANT: Only extract minPrice and maxPrice if the user explicitly mentions a price, budget, or range in their query. If the query does not mention price, budget, or amount, DO NOT include minPrice or maxPrice in the output.
If the user mentions a city, locality, or area, include it as "location".

Return ONLY a valid JSON object with the relevant keys and values. Use comma-separated values for multi-select fields. Only include keys that are relevant to the query. Example:
{{
  "category": "Residential,Commercial",
  "propertyType": "Flat/apartment,Commercial Office Space",
  "location": "bengaluru"
}}
"""
    try:
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a helpful assistant that extracts accurate property search filters from user queries for the /properties URL. Return only valid JSON."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=400,
            temperature=0,
        )
        import json
        result_text = response.choices[0].message.content.strip()
        if result_text.startswith("```json"):
            result_text = result_text[7:]
        if result_text.endswith("```"):
            result_text = result_text[:-3]
        result_text = result_text.strip()
        return json.loads(result_text)
    except Exception as e:
        print(f"AI filter extraction error: {e}")
        return {}


