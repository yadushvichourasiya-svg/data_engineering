"""DummyJSON API extraction functions."""

from typing import Any

import requests


RESOURCE_NAMES = ("products", "carts", "recipes", "users", "posts", "comments", "todos", "quotes")


def fetch_resource(base_url: str, resource: str) -> list[dict[str, Any]]:
    """Fetch every record exposed by one DummyJSON list endpoint."""
    if resource not in RESOURCE_NAMES:
        raise ValueError(f"Unsupported DummyJSON resource: {resource}")
    api_url = f"{base_url.rstrip('/')}/{resource}?limit=0"
    response = requests.get(api_url, timeout=30)
    response.raise_for_status()
    records = response.json().get(resource)
    if not isinstance(records, list):
        raise ValueError(f"API response does not contain a '{resource}' list")
    return records


def fetch_all_resources(base_url: str) -> dict[str, list[dict[str, Any]]]:
    """Fetch all public DummyJSON resources in one pipeline run."""
    return {resource: fetch_resource(base_url, resource) for resource in RESOURCE_NAMES}
