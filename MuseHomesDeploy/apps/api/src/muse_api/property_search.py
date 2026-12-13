"""PostgreSQL-only spatial and semantic property search primitives.

Coordinates are WGS84 (latitude, longitude); exact street addresses are never
selected by these discovery queries. Search embeddings are private app data.
"""

from __future__ import annotations

import math
import re
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


def search_properties_nearby(
    db: Session, *, latitude: float, longitude: float, radius_meters: int = 5_000, limit: int = 30
):
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Coordinates must be valid WGS84 latitude/longitude values.")
    if not 1 <= radius_meters <= 50_000:
        raise ValueError("Radius must be between 1 and 50,000 metres.")
    if not 1 <= limit <= 100:
        raise ValueError("Limit must be between 1 and 100.")

    return db.execute(
        text("""
            SELECT p.id, p.title, p.city, p.neighbourhood, p.property_type,
                   p.bedrooms, p.bathrooms, p.rent_amount_ngn, p.rent_period,
                   ST_Distance(
                       p.location,
                       ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326)::geography
                   ) AS distance_meters
            FROM properties AS p
            WHERE p.review_status = 'APPROVED'
              AND p.listing_status = 'AVAILABLE'
              AND p.location IS NOT NULL
              AND ST_DWithin(
                    p.location,
                    ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326)::geography,
                    :radius_meters
              )
            ORDER BY distance_meters ASC
            LIMIT :limit
        """),
        {"latitude": latitude, "longitude": longitude, "radius_meters": radius_meters, "limit": limit},
    ).mappings().all()


def search_properties_by_neighbourhood(db: Session, *, city: str, neighbourhood: str, limit: int = 30):
    city = city.strip()
    neighbourhood = neighbourhood.strip()
    if not city or len(city) > 80 or not neighbourhood or len(neighbourhood) > 100:
        raise ValueError("A city and neighbourhood are required.")
    if not 1 <= limit <= 100:
        raise ValueError("Limit must be between 1 and 100.")
    return db.execute(
        text("""
            SELECT p.id, p.title, p.city, p.neighbourhood, p.property_type,
                   p.bedrooms, p.bathrooms, p.rent_amount_ngn, p.rent_period
            FROM properties AS p
            WHERE p.review_status = 'APPROVED'
              AND p.listing_status = 'AVAILABLE'
              AND lower(p.city) = lower(:city)
              AND lower(p.neighbourhood) = lower(:neighbourhood)
            ORDER BY p.created_at DESC
            LIMIT :limit
        """),
        {"city": city, "neighbourhood": neighbourhood, "limit": limit},
    ).mappings().all()


def search_properties_semantically(
    db: Session, *, embedding: list[float], model_name: str, limit: int = 30
):
    if not embedding or len(embedding) > 16_000 or not all(math.isfinite(float(value)) for value in embedding):
        raise ValueError("A non-empty embedding with a supported dimension is required.")
    if not model_name or len(model_name) > 128:
        raise ValueError("A valid embedding model name is required.")
    if not 1 <= limit <= 100:
        raise ValueError("Limit must be between 1 and 100.")
    # Cast a serialized numeric vector at the SQL boundary. Exact ranking is
    # intentional until one embedding model and its dimensions are selected.
    vector_value = "[" + ",".join(format(float(value), ".9g") for value in embedding) + "]"
    return db.execute(
        text("""
            SELECT p.id, p.title, p.city, p.neighbourhood, p.property_type,
                   p.bedrooms, p.bathrooms, p.rent_amount_ngn, p.rent_period,
                   (e.embedding <=> CAST(:embedding AS vector)) AS cosine_distance
            FROM property_search_embeddings AS e
            JOIN properties AS p ON p.id = e.property_id
            WHERE e.model_name = :model_name
              AND e.dimensions = :dimensions
              AND p.review_status = 'APPROVED'
              AND p.listing_status = 'AVAILABLE'
            ORDER BY e.embedding <=> CAST(:embedding AS vector)
            LIMIT :limit
        """),
        {"embedding": vector_value, "model_name": model_name, "dimensions": len(embedding), "limit": limit},
    ).mappings().all()


def store_property_embedding(
    db: Session, *, property_id: UUID, embedding: list[float], model_name: str, content_sha256: str
) -> None:
    if not embedding or len(embedding) > 16_000 or not all(math.isfinite(float(value)) for value in embedding):
        raise ValueError("A finite, non-empty embedding with a supported dimension is required.")
    if not model_name or len(model_name) > 128:
        raise ValueError("A valid embedding model name is required.")
    if not re.fullmatch(r"[a-fA-F0-9]{64}", content_sha256):
        raise ValueError("content_sha256 must be a 64-character SHA-256 hex digest.")
    vector_value = "[" + ",".join(format(float(value), ".9g") for value in embedding) + "]"
    db.execute(
        text("""
            INSERT INTO property_search_embeddings
                (property_id, embedding, dimensions, model_name, content_sha256, updated_at)
            VALUES
                (:property_id, CAST(:embedding AS vector), :dimensions, :model_name, :content_sha256, now())
            ON CONFLICT (property_id) DO UPDATE SET
                embedding = EXCLUDED.embedding,
                dimensions = EXCLUDED.dimensions,
                model_name = EXCLUDED.model_name,
                content_sha256 = EXCLUDED.content_sha256,
                updated_at = now()
        """),
        {
            "property_id": property_id,
            "embedding": vector_value,
            "dimensions": len(embedding),
            "model_name": model_name,
            "content_sha256": content_sha256.lower(),
        },
    )
