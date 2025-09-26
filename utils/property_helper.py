import os
from typing import Dict, Any
from dotenv import load_dotenv
load_dotenv()

def prepare_description(row: Dict[Any, Any]) -> str:
    fields = [
        "property_title", "project_title", "project_type", "description",
        "property_type", "sale_type", "address", "locality", "state", "city",
        "pincode", "country", "landmarks", "car_parking", "balconies", "area",
        "carpet_area", "build_area", "bike_parking", "power_backup",
        "bedrooms", "bathrooms", "floor_no", "total_floors", "furnishing",
        "age_of_property", "facing", "road_width", "gated_community",
        "locality_type", "specific_commercial_type", "status", "price",
        "price_type", "deposit_type", "deposit_price", "price_tax_type",
        "maintenance_fee", "project_name", "project_description", "rera_number", "no_of_apartment",
        "furnishing_status", "total_block", "total_floor", "project_status",
        "launch_date", "possesion_date", "project_aminities"
    ]
    return " ".join(str(row.get(f, "")) for f in fields if row.get(f))

def make_property_url(id: str, property_title: str) -> str:
    frontend_base_url = os.getenv("FRONTEND_BASE_URL", "https://rm-fe.perimattic.dev")
    slug = (property_title or "").strip().lower().replace(" ", "-")
    return f"{frontend_base_url}/property/{id}/{slug}"
