from urllib.parse import urlencode, quote
import os
from dotenv import load_dotenv
load_dotenv()
def parse_query_to_filters(query: str):
    import re
    filters = {}
    q = query.lower()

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
    if "furnished" in q:
        furnishing.append("Furnished")
    if "semi furnished" in q or "semifurnished" in q:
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
    if "sale" in q:
        sale_types.append("Sale")
    if "joint development" in q:
        sale_types.append("Joint Development")
    if "lease" in q or "rent" in q:
        sale_types.append("Lease")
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

    loc_match = re.search(r'(?:in|at|near|around)\s+([a-zA-Z\s]+)', query, re.IGNORECASE)
    if loc_match:
        location = loc_match.group(1).strip().rstrip(".")
        filters["location"] = location.title()

    crore_pattern = r'(\d+(\.\d+)?)\s*crore'
    lakh_pattern = r'(\d+(\.\d+)?)\s*lakh'
    above_pattern = r'(above|greater than|more than|over)\s*(\d+(\.\d+)?)(\s*crore|\s*lakh)'
    below_pattern = r'(below|less than|under)\s*(\d+(\.\d+)?)(\s*crore|\s*lakh)'
    between_pattern = r'(?:between|from)\s*(\d+(\.\d+)?)(\s*crore|\s*lakh)?\s*(?:to|and|-)\s*(\d+(\.\d+)?)(\s*crore|\s*lakh)?'

    def to_int(val, unit):
        val = float(val)
        if unit and "crore" in unit:
            return int(val * 1e7)
        elif unit and "lakh" in unit:
            return int(val * 1e5)
        return int(val)

    m = re.search(between_pattern, q)
    if m:
        min_val, min_unit, max_val, max_unit = m.group(1), m.group(3), m.group(4), m.group(6)
        min_price = to_int(min_val, min_unit)
        max_price = to_int(max_val, max_unit)
        filters["minPrice"] = min_price
        filters["maxPrice"] = max_price
        filters["budget"] = f"₹{min_price:,} - ₹{max_price:,}"
        return filters

    m = re.search(above_pattern, q)
    if m:
        min_val, min_unit = m.group(2), m.group(4)
        min_price = to_int(min_val, min_unit)
        filters["minPrice"] = min_price
        filters["budget"] = f"Above ₹{min_price:,}"
        return filters

    m = re.search(below_pattern, q)
    if m:
        max_val, max_unit = m.group(2), m.group(4)
        max_price = to_int(max_val, max_unit)
        filters["maxPrice"] = max_price
        filters["budget"] = f"Below ₹{max_price:,}"
        return filters

    price_match = re.search(r'(\d+(\.\d+)?)(\s*lakh|\s*crore)?\s*(?:to|-|and)\s*(\d+(\.\d+)?)(\s*lakh|\s*crore)?', q)
    if price_match:
        min_val, min_unit, max_val, max_unit = price_match.group(1), price_match.group(3), price_match.group(4), price_match.group(6)
        min_price = to_int(min_val, min_unit)
        max_price = to_int(max_val, max_unit)
        filters["minPrice"] = min_price
        filters["maxPrice"] = max_price
        filters["budget"] = f"₹{min_price:,} - ₹{max_price:,}"
        return filters

    m = re.search(r'(?:above|over|greater than|more than)\s*(\d+(\.\d+)?)(\s*crore|\s*lakh)', q)
    if m:
        min_val, min_unit = m.group(1), m.group(3)
        min_price = to_int(min_val, min_unit)
        filters["minPrice"] = min_price
        filters["budget"] = f"Above ₹{min_price:,}"
        return filters

    m = re.search(r'(?:below|under|less than)\s*(\d+(\.\d+)?)(\s*crore|\s*lakh)', q)
    if m:
        max_val, max_unit = m.group(1), m.group(3)
        max_price = to_int(max_val, max_unit)
        filters["maxPrice"] = max_price
        filters["budget"] = f"Below ₹{max_price:,}"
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

    return filters


def build_properties_url(filters: dict):
    base_url = os.getenv("FRONTEND_BASE_URL", "https://rm-fe.perimattic.dev") + "/properties"
    params = {k: v for k, v in filters.items() if v}
    
    if "location" in params and params["location"]:
        params["searchQuery"] = params["location"].title()
        del params["location"]
    return f"{base_url}?{urlencode(params, quote_via=quote)}" if params else base_url

