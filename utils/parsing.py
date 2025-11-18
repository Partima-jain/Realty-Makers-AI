from urllib.parse import urlencode, quote
import os
import re
from dotenv import load_dotenv
load_dotenv()

def parse_query_to_filters(query: str):
    
    filters = {}
    q = query.lower().strip()
    
    
    generic_question_starters = [
        "what are", "what is", "what's", "how much", "how many",
        "tell me about", "explain", "why", "when", "who",
        "can you tell", "could you tell", "please tell"
    ]
    
    if any(q.startswith(starter) for starter in generic_question_starters):
        known_cities = [
            "mumbai", "delhi", "bangalore", "bengaluru", "hyderabad", "chennai",
            "kolkata", "pune", "ahmedabad", "jaipur", "surat", "lucknow",
            "kanpur", "nagpur", "indore", "thane", "bhopal", "visakhapatnam",
            "koramangala", "whitefield", "indiranagar", "marathahalli", "hsr",
            "andheri", "bandra", "powai", "gurgaon", "noida", "dwarka"
        ]
        
        has_location = any(city in q for city in known_cities)
        has_bhk = bool(re.search(r'\d+\s*bhk', q))
        has_property_type = any(pt in q for pt in ["flat", "apartment", "villa", "plot", "office", "warehouse"])
        
        if not (has_location or has_bhk or has_property_type):
            print(f"Regex parser: Generic question without specifics - {query}")
            return {}
    
    price_keywords = ["price", "cost", "rate", "how much"]
    has_price_question = any(kw in q for kw in price_keywords)
    if has_price_question and not any(city in q for city in ["mumbai", "delhi", "bangalore", "bengaluru", "hyderabad", "chennai", "pune"]):
        print(f"Regex parser: Generic price question - {query}")
        return {}
    
   
    if "residential" in q:
        filters["category"] = "Residential"
    elif "commercial" in q:
        filters["category"] = "Commercial"

    property_types = [
        ("flat", "Flat/apartment"),
        ("apartment", "Flat/apartment"),
        ("office", "Commercial Office Space"),
        ("plot", "Plot/land"),
        ("land", "Plot/land"),
        ("independent house", "Independent House"),
        ("villa", "Villa"),
        ("warehouse", "Warehouse/ Godown"),
        ("godown", "Warehouse/ Godown"),
    ]
    prop_types_found = []
    for key, val in property_types:
        if key in q and val not in prop_types_found:
            prop_types_found.append(val)
    if prop_types_found:
        filters["propertyType"] = ",".join(prop_types_found)

    bhk_matches = re.findall(r'(\d+)\s*bhk', q)
    if bhk_matches:
        configs = [f"{bhk.strip()} BHK" for bhk in bhk_matches]
        filters["configuration"] = ",".join(configs)

    if "ready to move" in q:
        filters["constructionStatus"] = "Ready To Move"
    elif "under construction" in q:
        filters["constructionStatus"] = "Under Construction"

    furnishing = []
    if "furnished" in q and "unfurnished" not in q and "semi" not in q:
        furnishing.append("Furnished")
    if "semi furnished" in q or "semifurnished" in q or "semi-furnished" in q:
        furnishing.append("Semi Furnished")
    if "unfurnished" in q:
        furnishing.append("Unfurnished")
    if furnishing:
        filters["furnishing"] = ",".join(furnishing)

    more_filters = []
    if "new property" in q or "newly built" in q:
        more_filters.append("New Property")
    if "resale" in q:
        more_filters.append("Resale")
    if more_filters:
        filters["moreFilters"] = ",".join(more_filters)

    sale_types = []
    if re.search(r'\bfor sale\b|\bsale\b(?!\s*type)', q):
        sale_types.append("Sale")
    if re.search(r'\bfor rent\b|\bfor lease\b|\brenting\b|\bleasing\b', q):
        sale_types.append("Lease")
    if "joint development" in q:
        sale_types.append("Joint Development")
    if sale_types:
        filters["saleType"] = ",".join(sale_types)

    amenities_map = [
        ("clubhouse", "Clubhouse"),
        ("fire safety", "Fire Safety"),
        ("garden", "Garden"),
        ("gym", "Gym"),
        ("play area", "Play Area"),
        ("security", "Security"),
        ("parking", "Parking"),
        ("lift", "Lift"),
        ("swimming pool", "Swimming Pool"),
        ("power backup", "Power Backup"),
    ]
    amenities_found = []
    for key, val in amenities_map:
        if key in q and val not in amenities_found:
            amenities_found.append(val)
    if amenities_found:
        filters["amenities"] = ",".join(amenities_found)

    loc_match = re.search(r'(?:in|at|near|around)\s+([a-zA-Z\s]{3,25})(?:\s|$|,|\.)', query, re.IGNORECASE)
    if loc_match:
        location = loc_match.group(1).strip()
        
        invalid_terms = [
            "what", "where", "how", "why", "when", "who",
            "are", "the", "current", "price", "properties",
            "property", "cost", "much", "many", "some",
            "terms", "get", "return", "invest", "investment",
            "should", "can", "will", "would", "could"
        ]
        
        known_cities = [
            "mumbai", "delhi", "bangalore", "bengaluru", "hyderabad", "chennai",
            "kolkata", "pune", "ahmedabad", "jaipur", "surat", "lucknow",
            "kanpur", "nagpur", "indore", "thane", "bhopal", "visakhapatnam",
            "koramangala", "whitefield", "indiranagar", "marathahalli", "hsr",
            "andheri", "bandra", "powai", "gurgaon", "noida", "dwarka"
        ]
        
        location_words = location.lower().split()
        is_valid_location = (
            not any(term in location_words for term in invalid_terms) and
            any(city in location.lower() for city in known_cities) and
            len(location) >= 3
        )
        
        if is_valid_location:
            filters["location"] = location.title()
        else:
            print(f"Regex parser: Rejected invalid location - {location}")

    price_keywords = ["crore", "lakh", "₹", "rs", "rupees"]
    if any(word in q for word in price_keywords):
        crore_pattern = r'(\d+(?:\.\d+)?)\s*crore'
        lakh_pattern = r'(\d+(?:\.\d+)?)\s*lakh'
        above_pattern = r'(?:above|greater than|more than|over)\s*(\d+(?:\.\d+)?)(\s*crore|\s*lakh)'
        below_pattern = r'(?:below|less than|under)\s*(\d+(?:\.\d+)?)(\s*crore|\s*lakh)'
        between_pattern = r'(?:between|from)\s*(\d+(?:\.\d+)?)(\s*crore|\s*lakh)?\s*(?:to|and|-)\s*(\d+(?:\.\d+)?)(\s*crore|\s*lakh)?'

        def to_int(val, unit):
            val = float(val)
            if unit and "crore" in unit:
                return int(val * 1e7)
            elif unit and "lakh" in unit:
                return int(val * 1e5)
            return int(val)

        m = re.search(between_pattern, q)
        if m:
            min_val, min_unit, max_val, max_unit = m.group(1), m.group(2), m.group(3), m.group(4)
            min_price = to_int(min_val, min_unit)
            max_price = to_int(max_val, max_unit)
            filters["minPrice"] = min_price
            filters["maxPrice"] = max_price
            filters["budget"] = f"₹{min_price:,} - ₹{max_price:,}"
            return filters

        m = re.search(above_pattern, q)
        if m:
            min_val, min_unit = m.group(1), m.group(2)
            min_price = to_int(min_val, min_unit)
            filters["minPrice"] = min_price
            filters["budget"] = f"Above ₹{min_price:,}"
            return filters

        m = re.search(below_pattern, q)
        if m:
            max_val, max_unit = m.group(1), m.group(2)
            max_price = to_int(max_val, max_unit)
            filters["maxPrice"] = max_price
            filters["budget"] = f"Below ₹{max_price:,}"
            return filters

        price_match = re.search(r'(\d+(?:\.\d+)?)(\s*lakh|\s*crore)?\s*(?:to|-|and)\s*(\d+(?:\.\d+)?)(\s*lakh|\s*crore)?', q)
        if price_match:
            min_val, min_unit, max_val, max_unit = price_match.group(1), price_match.group(2), price_match.group(3), price_match.group(4)
            min_price = to_int(min_val, min_unit)
            max_price = to_int(max_val, max_unit)
            filters["minPrice"] = min_price
            filters["maxPrice"] = max_price
            filters["budget"] = f"₹{min_price:,} - ₹{max_price:,}"
            return filters

        m = re.search(crore_pattern, q)
        if m:
            min_price = to_int(m.group(1), "crore")
            filters["minPrice"] = min_price
            filters["budget"] = f"Above ₹{min_price:,}"
            return filters
            
        m = re.search(lakh_pattern, q)
        if m:
            min_price = to_int(m.group(1), "lakh")
            filters["minPrice"] = min_price
            filters["budget"] = f"Above ₹{min_price:,}"
            return filters

    print(f"Regex parser: Extracted filters - {filters}")
    return filters


def build_properties_url(filters: dict) -> str:
    base_url = os.environ.get("FRONTEND_BASE_URL", "https://realty-fe.perimattic.dev") + "/properties"
    params = {}

    def format_value(key, value):
        if key in ["category", "constructionStatus", "furnishing", "moreFilters", "saleType", "amenities"]:
            if isinstance(value, list):
                items = [str(v).strip() for v in value]
            else:
                items = [str(v).strip() for v in value.split(",")]
            return ",".join([i.title() for i in items if i])
        elif key == "propertyType":
            if isinstance(value, list):
                items = [str(v).strip() for v in value]
            else:
                items = [str(v).strip() for v in value.split(",")]
            return ",".join([i.replace("/", "%2F") for i in items if i])
        elif key == "configuration":
            if isinstance(value, list):
                items = [str(v).strip() for v in value]
            else:
                items = [str(v).strip() for v in value.split(",")]
            return ",".join([i.upper() for i in items if i])
        else:
            return str(value).strip()

    for key, value in filters.items():
        if isinstance(value, list):
            params[key] = format_value(key, value)
        else:
            params[key] = format_value(key, value)
    if "location" in params and params["location"]:
        params["searchQuery"] = params["location"].title().replace(" ", "+")
        del params["location"]

    query_string = urlencode(params, doseq=False)
    return f"{base_url}?{query_string}" if query_string else base_url

