"""Safe, explainable preflight checks for property media.

These checks produce evidence for listing review. They never approve a property by
themselves: image texture is not proof of a watermark, ownership, or an amenity.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from typing import Any

import imagehash
from PIL import Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
HASH_DISTANCE_REVIEW_THRESHOLD = 6
WATERMARK_EDGE_DENSITY_THRESHOLD = 0.08
WATERMARK_CORNER_CONTRAST_THRESHOLD = 48.0

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

FEATURE_LABELS = {
    "pop_ceiling": {"pop ceiling", "plaster ceiling"},
    "tiled_floor": {"tiled floor", "floor tile"},
    "prepaid_meter": {"prepaid meter", "electricity meter"},
    "fenced_compound": {"fenced compound", "compound fence"},
    "road_access": {"paved road", "road access", "street"},
    "kitchen_cabinetry": {"kitchen cabinet", "kitchen cabinetry"},
}


@dataclass(frozen=True)
class PhotoAssessment:
    sha256: str
    perceptual_hash: str
    duplicate_match: str | None
    watermark_candidate: bool
    watermark_evidence: tuple[str, ...]
    extracted_features: dict[str, dict[str, Any]]
    review_required: bool
    decision: str = "PENDING_LISTING_REVIEW"


def _validate_and_normalize_image(contents: bytes, claimed_mime_type: str) -> Image.Image:
    if claimed_mime_type.lower() not in ALLOWED_MIME_TYPES:
        raise ValueError("Only JPEG, PNG, and WebP images are accepted.")
    if not contents or len(contents) > MAX_IMAGE_BYTES:
        raise ValueError("Image is empty or exceeds the 15 MB upload limit.")
    try:
        with Image.open(io.BytesIO(contents)) as source:
            if source.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValueError("The image content does not match an accepted format.")
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise ValueError("Image dimensions exceed the supported limit.")
            source.verify()
        with Image.open(io.BytesIO(contents)) as source:
            normalized = ImageOps.exif_transpose(source).convert("RGB")
            normalized.load()
            return normalized
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("The image could not be safely decoded.") from exc


def _corner_watermark_evidence(image: Image.Image) -> tuple[str, ...]:
    """Flag unusual corner edges/contrast as a review clue, not a watermark verdict."""
    width, height = image.size
    corner_boxes = {
        "bottom_left": (0, int(height * 0.72), int(width * 0.30), height),
        "bottom_right": (int(width * 0.70), int(height * 0.72), width, height),
        "top_left": (0, 0, int(width * 0.30), int(height * 0.18)),
        "top_right": (int(width * 0.70), 0, width, int(height * 0.18)),
    }
    evidence: list[str] = []
    for name, box in corner_boxes.items():
        region = image.crop(box).convert("L")
        if region.width < 8 or region.height < 8:
            continue
        contrast = ImageStat.Stat(region).stddev[0]
        edges = region.filter(ImageFilter.FIND_EDGES)
        edge_histogram = edges.histogram()
        pixel_count = max(1, region.width * region.height)
        edge_density = sum(edge_histogram[64:]) / pixel_count
        if contrast >= WATERMARK_CORNER_CONTRAST_THRESHOLD and edge_density >= WATERMARK_EDGE_DENSITY_THRESHOLD:
            evidence.append(f"{name}: high corner contrast and edge density")
    return tuple(evidence)


def normalize_custom_labels(labels: list[dict[str, Any]], minimum_confidence: float = 85.0) -> dict[str, dict[str, Any]]:
    """Map configured custom-model labels to manuscript features above a confidence floor."""
    output: dict[str, dict[str, Any]] = {}
    aliases = {alias: feature for feature, values in FEATURE_LABELS.items() for alias in values}
    for label in labels:
        name = str(label.get("Name", "")).strip().lower()
        confidence = float(label.get("Confidence", 0.0))
        feature = aliases.get(name)
        if feature and confidence >= minimum_confidence:
            prior = output.get(feature)
            if prior is None or confidence > prior["confidence"]:
                output[feature] = {"confidence": round(confidence / 100, 3), "source": "configured_custom_vision_model"}
    return output


def assess_property_photo(
    contents: bytes,
    claimed_mime_type: str,
    existing_hashes: list[str] | None = None,
    custom_model_labels: list[dict[str, Any]] | None = None,
) -> PhotoAssessment:
    """Compute deduplication/watermark evidence and optional configured-model tags."""
    image = _validate_and_normalize_image(contents, claimed_mime_type)
    perceptual_hash = str(imagehash.dhash(image, hash_size=8))
    duplicate_match = None
    for stored_hash in existing_hashes or []:
        try:
            distance = imagehash.hex_to_hash(stored_hash) - imagehash.hex_to_hash(perceptual_hash)
        except (ValueError, TypeError):
            continue
        if distance <= HASH_DISTANCE_REVIEW_THRESHOLD:
            duplicate_match = stored_hash
            break
    watermark_evidence = _corner_watermark_evidence(image)
    features = normalize_custom_labels(custom_model_labels or [])
    return PhotoAssessment(
        sha256=hashlib.sha256(contents).hexdigest(),
        perceptual_hash=perceptual_hash,
        duplicate_match=duplicate_match,
        watermark_candidate=bool(watermark_evidence),
        watermark_evidence=watermark_evidence,
        extracted_features=features,
        review_required=bool(duplicate_match or watermark_evidence),
    )

