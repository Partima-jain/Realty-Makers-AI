import asyncio
from openai import OpenAI
import os
from dotenv import load_dotenv
import re
load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


async def query_to_filters(query: str) -> dict:
   
    
    generic_question_patterns = [
        "what are", "what is", "how much", "how many", "tell me about",
        "explain", "why", "when", "who", "current prices", "price range",
        "average price", "typical price", "market price", "property prices"
    ]
    
    query_lower = query.lower().strip()
    
    is_generic = any(pattern in query_lower for pattern in generic_question_patterns)
    has_specific_location = False
    
    known_cities = [
        "mumbai", "delhi", "bangalore", "bengaluru", "hyderabad", "chennai",
        "kolkata", "pune", "ahmedabad", "jaipur", "surat", "lucknow",
        "kanpur", "nagpur", "indore", "thane", "bhopal", "visakhapatnam",
        "pimpri", "patna", "vadodara", "ghaziabad", "ludhiana", "agra",
        "koramangala", "whitefield", "indiranagar", "marathahalli", "hsr layout",
        "andheri", "bandra", "powai", "gurgaon", "noida", "dwarka"
    ]
    
    has_specific_location = any(city in query_lower for city in known_cities)
    
    if is_generic and not has_specific_location:
        print(f"Generic question detected without specific location: {query}")
        return {}
    
    filter_keys = [
        "category", "propertyType", "configuration", "constructionStatus", "furnishing",
        "moreFilters", "saleType", "amenities", "minPrice", "maxPrice", "budget"
    ]
    
    example_url = (
        "https://rm-fe.perimattic.dev/properties?"
        "category=Residential,Commercial&"
        "propertyType=Flat/apartment,Commercial Office Space,Plot/land,Independent House,Warehouse/ Godown,Villa,Farm House&"
        "configuration=3 BHK,2 BHK,1 BHK,4 BHK&"
        "constructionStatus=Ready To Move,Under Construction&"
        "furnishing=Furnished,Semi Furnished,Unfurnished&"
        "moreFilters=New Property,Resale&"
        "saleType=Sale,Joint Development,Lease&"
        "amenities=Clubhouse,Fire Safety,Garden,Gym,Play Area,Security,Swimming Pool,Yoga Center&"
        "minPrice=&maxPrice="
    )
    
    prompt = f"""
You are a property search assistant. Extract ONLY filters that are EXPLICITLY mentioned in the query.

User Query: "{query}"

CRITICAL RULES:
1. DO NOT infer or assume any filters that aren't explicitly and clearly mentioned
2. Category (Residential/Commercial) should ONLY be added if those exact words appear
3. Price filters should ONLY be added if numbers with crore/lakh/rupees are mentioned
4. NO default or assumed values
5. If user just mentions "flat" or "apartment", only add propertyType, don't assume it's Residential
6. Location must be a real specific existing city/area name
7. Only include filters that match the user's exact words
8. If user mentions "3 BHK", add configuration: "3 BHK" (do NOT include any prefix/suffix like 'Cozy', 'Spacious', etc. Only the number and 'BHK')
9. If user mentions a known specific existing city/locality, add location
10. filter values can only be from any of the values from {example_url}

Examples:
Query: "3 BHK flat in Hyderabad"
Valid Response: {{
    "propertyType": "Flat/apartment",
    "configuration": "3 BHK",
    "location": "Hyderabad"
}}

Query: "residential properties under 1 crore"
Valid Response: {{
    "category": "Residential",
    "maxPrice": 10000000
}}

Return ONLY the filters explicitly mentioned in the query. No assumptions or inferred values.
"""

    try:
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model="gpt-3.5-turbo",
            messages=[
                {
                    "role": "system", 
                    "content": """You are a strict property filter extractor.
ONLY include filters that exactly match user's words.
NO inferred or assumed values.
NO default categories.
NO price filters without numbers.
If user mentions '3 BHK', add configuration: '3 BHK'.
If user mentions a known city/locality, add location."""
                },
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
        
        filters = json.loads(result_text)

        def normalize_filter_value(val):
            return val.lower().replace(" or ", ",",).strip() if isinstance(val, str) else val

        property_type_map = {
            "flat": "Flat/apartment",
            "apartment": "Flat/apartment",
            "plot": "Plot/land",
            "land": "Plot/land",
            "commercial office space": "Commercial Office Space",
            "office": "Commercial Office Space",
            "independent house": "Independent House",
            "warehouse": "Warehouse/ Godown",
            "godown": "Warehouse/ Godown",
            "villa": "Villa",
            "farm house": "Farm House"
        }
        for k in list(filters.keys()):
            filters[k] = normalize_filter_value(filters[k])

        if "propertyType" in filters:
            val = filters["propertyType"]
            mapped_types = []
            for part in [v.strip() for v in val.split(",")]:
                mapped = property_type_map.get(part)
                if mapped and mapped not in mapped_types:
                    mapped_types.append(mapped)
                elif part in property_type_map.values() and part not in mapped_types:
                    mapped_types.append(part)
            if mapped_types:
                filters["propertyType"] = ",".join(mapped_types)
            else:
                filters["propertyType"] = filters["propertyType"]

        if "location" in filters:
            loc = filters["location"].lower()
            invalid_location_terms = [
                "what", "how", "where", "when", "why", "who", "are", "the", "of",
                "much", "many", "about", "cost", "tell", "terms", "get", "return",
                "invest", "investment", "should", "can", "will", "would", "could"
            ]
            if any(term in loc for term in invalid_location_terms):
                print(f"Removing invalid location: {filters['location']}")
                filters.pop("location", None)
            else:
                location_regex = r"^[a-zA-Z\s\.\-]{2,}$"
                if not re.match(location_regex, filters["location"], re.IGNORECASE):
                    print(f"Removing non-specific location (regex failed): {filters['location']}")
                    filters.pop("location", None)
                
                elif not any(city in loc for city in known_cities):
                    print(f"Location '{filters['location']}' not in known cities, but accepted by regex.")

        if "saleType" in filters:
            if not any(word in query_lower for word in ["rent", "lease", "sale", "buy"]):
                print(f"Removing incorrect saleType: {filters['saleType']}")
                filters.pop("saleType", None)
        
        filters = {
            k: v for k, v in filters.items() 
            if v not in ("", None, "int", "string", "placeholder")
        }
        
        if "category" in filters and "residential" not in query_lower and "commercial" not in query_lower:
            filters.pop("category")
            
        if ("minPrice" in filters or "maxPrice" in filters) and not any(word in query_lower for word in ["crore", "lakh", "₹", "rs", "rupees"]):
            filters.pop("minPrice", None)
            filters.pop("maxPrice", None)
            filters.pop("budget", None)
        
        if not filters:
            print(f"No valid filters extracted from: {query}")
            return {}
        
        print(f"Extracted filters: {filters}")
        return filters
        
    except Exception as e:
        print(f"AI filter extraction error: {e}")
        return {}
