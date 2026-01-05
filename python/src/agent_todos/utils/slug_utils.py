"""Slug generation utilities."""

import re
import unicodedata


def generate_unique_slug(title: str, existing_slugs: set[str] | None = None) -> str:
    """Generate a unique URL-friendly slug from a title."""
    if existing_slugs is None:
        existing_slugs = set()

    # Convert to lowercase
    slug = title.lower()

    # Remove accents and special characters
    slug = unicodedata.normalize("NFKD", slug)
    slug = slug.encode("ascii", "ignore").decode("ascii")

    # Replace spaces and special characters with hyphens
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[-\s]+", "-", slug)

    # Remove leading/trailing hyphens
    slug = slug.strip("-")

    # If empty, use a default
    if not slug:
        slug = "todos"

    # Ensure uniqueness
    base_slug = slug
    counter = 1
    while slug in existing_slugs:
        slug = f"{base_slug}-{counter}"
        counter += 1

    return slug

