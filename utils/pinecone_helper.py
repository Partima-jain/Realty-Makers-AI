import asyncio
from pinecone import Pinecone, ServerlessSpec
from typing import Dict, Any, Optional
import os
from .openai_helper import get_embedding
from .property_helper import prepare_description
from dotenv import load_dotenv
load_dotenv()

PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
PINECONE_ENV = os.getenv("PINECONE_ENV")
PINECONE_INDEX_NAME = os.getenv("PINECONE_INDEX")

if not PINECONE_ENV or "-" in PINECONE_ENV:
    if PINECONE_ENV and "-" in PINECONE_ENV:
        parts = PINECONE_ENV.split("-")
        if len(parts) >= 3:
            PINECONE_ENV = "-".join(parts[:3])
        else:
            raise RuntimeError("Set PINECONE_ENV to your Pinecone region, e.g. 'us-east-1'")
    else:
        raise RuntimeError("Set PINECONE_ENV to your Pinecone region, e.g. 'us-east-1'")

pc = Pinecone(api_key=PINECONE_API_KEY)
EMBEDDING_DIM = 1536

index_names = pc.list_indexes().names()
if PINECONE_INDEX_NAME in index_names:
    index_info = pc.describe_index(PINECONE_INDEX_NAME)
    if getattr(index_info, "dimension", None) != EMBEDDING_DIM:
        pc.delete_index(PINECONE_INDEX_NAME)
        pc.create_index(
            name=PINECONE_INDEX_NAME,
            dimension=EMBEDDING_DIM,
            metric="cosine",
            spec=ServerlessSpec(cloud="aws", region=PINECONE_ENV),
        )
else:
    pc.create_index(
        name=PINECONE_INDEX_NAME,
        dimension=EMBEDDING_DIM,
        metric="cosine",
        spec=ServerlessSpec(cloud="aws", region=PINECONE_ENV),
    )

index = pc.Index(PINECONE_INDEX_NAME)

async def upsert_property(row: Dict[Any, Any]) -> Optional[str]:
    description = prepare_description(row)
    if not row.get("id") or not row.get("property_status") == "Approved":
        return None
    embedding = await asyncio.to_thread(get_embedding, description)
    vector = {
        "id": str(row["id"]),
        "values": embedding,
        "metadata": {
            "property_title": row.get("property_title", ""),
            "description": description
        }
    }
    await asyncio.to_thread(index.upsert, vectors=[vector])
    return row["id"]

def get_index():
    return index
