"""Discovery metadata, JSON Schema and LLM guide for the public site."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import Settings
from .models import Snapshot

REPO_URL = "https://github.com/charlesroper/opencode-deals-monitor"
LICENSE_URL = f"{REPO_URL}/blob/main/LICENSE"
SCHEMA_FILENAME = "deals.schema.json"
LLMS_FILENAME = "llms.txt"
SOCIAL_CARD_FILENAME = "social-card.png"
SOCIAL_CARD_PATH = Path(__file__).with_name(SOCIAL_CARD_FILENAME)
SOCIAL_CARD_WIDTH = 1200
SOCIAL_CARD_HEIGHT = 630

PAGE_DESCRIPTION = (
    "OpenCode Go deals and changes: monthly allowances, Estimated requests, prices, "
    "free models, Arena scores and Epoch ECI, checked every 6 hours. Atom feed and JSON."
)
UPDATE_CADENCE = "Checked every 6 hours; quiet checks leave the published files untouched."
RIGHTS_STATEMENT = (
    f"Monitor code is MIT-licensed ({LICENSE_URL}). Arena.ai Code Arena data and "
    "Epoch AI ECI data are used under CC BY 4.0. models.dev and OpenCode Go console "
    "data remain subject to their own terms."
)

SOURCES: tuple[dict[str, str], ...] = (
    {"name": "models.dev", "url": "https://models.dev/api.json"},
    {"name": "OpenCode Go console", "url": "https://opencode.ai/console/go"},
    {
        "name": "Arena.ai Code Arena",
        "url": "https://arena.ai/leaderboard/code/webdev",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
    },
    {
        "name": "Epoch AI ECI",
        "url": "https://epoch.ai/eci",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
    },
)

_NULLABLE_STRING = {"type": ["string", "null"]}
_NULLABLE_NUMBER = {"type": ["number", "null"]}
_NULLABLE_INTEGER = {"type": ["integer", "null"]}
_NULLABLE_DATE = {"type": ["string", "null"], "format": "date"}
_NULLABLE_DATETIME = {"type": ["string", "null"], "format": "date-time"}
_NULLABLE_URI = {"type": ["string", "null"], "format": "uri"}

_MODEL_PROPERTIES: dict[str, dict[str, Any]] = {
    "key": {"type": "string", "description": "Normalised join key used in models."},
    "id": {"type": "string", "description": "Model ID from the provider listing."},
    "name": {"type": "string", "description": "Display name."},
    "canonical_model_id": {
        **_NULLABLE_STRING,
        "description": "Canonical model version identifier.",
    },
    "providers": {
        "type": "array",
        "items": {"type": "string"},
        "description": "models.dev providers that list the model.",
    },
    "context_limit": {**_NULLABLE_INTEGER, "description": "Context window in tokens."},
    "output_limit": {**_NULLABLE_INTEGER, "description": "Maximum output in tokens."},
    "input_cost_per_m": {
        **_NULLABLE_NUMBER,
        "description": "Input price in US dollars per million tokens.",
    },
    "output_cost_per_m": {
        **_NULLABLE_NUMBER,
        "description": "Output price in US dollars per million tokens.",
    },
    "go_allowance": {
        **_NULLABLE_STRING,
        "description": "Go monthly allowance as shown on the OpenCode Go console.",
    },
    "go_plus_allowance": {
        **_NULLABLE_STRING,
        "description": "Go Plus monthly allowance as shown on the OpenCode Go console.",
    },
    "go_estimated_requests_per_5h": {
        **_NULLABLE_STRING,
        "description": "Go Estimated requests in a five-hour window, as shown on the console.",
    },
    "go_plus_estimated_requests_per_5h": {
        **_NULLABLE_STRING,
        "description": "Go Plus Estimated requests in a five-hour window, as shown on the console.",
    },
    "badges": {
        "type": "array",
        "items": {"type": "string"},
        "description": "Promotional badges shown on the OpenCode Go console.",
    },
    "is_free": {"type": "boolean", "description": "Whether the model has a free tier."},
    "is_deprecated": {"type": "boolean", "description": "Whether the model is deprecated."},
    "first_seen": {"type": "string", "format": "date", "description": "Date first tracked."},
    "allowance_since": {
        **_NULLABLE_DATE,
        "description": "Date the current allowance started, or null when unknown.",
    },
    "last_changed": {
        **_NULLABLE_DATE,
        "description": "Date of the most recent tracked-field change.",
    },
    "last_trend": {
        "enum": ["up", "down", None],
        "description": "Direction of the most recent change: up, down or null.",
    },
    "info_url": {
        **_NULLABLE_URI,
        "description": "Artificial Analysis model page when one was verified.",
    },
    "info_checked": {
        **_NULLABLE_DATE,
        "description": "Date info_url was last checked.",
    },
    "epoch_url": {
        **_NULLABLE_URI,
        "description": "Verified Epoch AI model page when one exists.",
    },
    "epoch_url_checked": {
        **_NULLABLE_DATE,
        "description": "Date epoch_url was last checked.",
    },
    "epoch_eci": {
        **_NULLABLE_NUMBER,
        "description": "Epoch ECI score, or null when the model has no match.",
    },
    "epoch_checked": {
        **_NULLABLE_DATE,
        "description": "Date epoch_eci last changed.",
    },
    "opencode_url": {
        **_NULLABLE_URI,
        "description": "OpenCode model page when one was verified.",
    },
    "opencode_checked": {
        **_NULLABLE_DATE,
        "description": "Date opencode_url was last checked.",
    },
    "arena_rating": {
        **_NULLABLE_NUMBER,
        "description": "Arena score, or null when the model has no match.",
    },
    "arena_url": {
        **_NULLABLE_URI,
        "description": "Code Arena model page or the Code Arena leaderboard.",
    },
    "arena_checked": {
        **_NULLABLE_DATE,
        "description": "Date arena_rating or arena_url last changed.",
    },
}


def build_deals_document(snapshot: Snapshot, settings: Settings) -> dict[str, Any]:
    """Return the public deals.json document: snapshot plus discovery metadata."""
    base = settings.base_url
    document: dict[str, Any] = {
        "$schema": f"{base}/{SCHEMA_FILENAME}",
        "description": PAGE_DESCRIPTION,
        "homepage": f"{base}/",
        "update_cadence": UPDATE_CADENCE,
        "rights": RIGHTS_STATEMENT,
        "sources": [dict(source) for source in SOURCES],
    }
    document.update(snapshot)
    return document


def build_deals_schema(settings: Settings) -> dict[str, Any]:
    """Return the JSON Schema for the public deals.json document."""
    base = settings.base_url
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"{base}/{SCHEMA_FILENAME}",
        "title": "OpenCode Go Deals Monitor snapshot",
        "description": PAGE_DESCRIPTION,
        "type": "object",
        "additionalProperties": False,
        "required": [
            "$schema",
            "description",
            "homepage",
            "update_cadence",
            "rights",
            "sources",
            "updated_at",
            "console_html_verified_at",
            "console_html_degraded",
            "models",
        ],
        "properties": {
            "$schema": {"type": "string", "format": "uri"},
            "description": {"type": "string"},
            "homepage": {"type": "string", "format": "uri"},
            "update_cadence": {"type": "string"},
            "rights": {"type": "string"},
            "sources": {
                "type": "array",
                "items": {"$ref": "#/$defs/source"},
            },
            "updated_at": {
                "type": "string",
                "format": "date-time",
                "description": "Publication time of the latest published change.",
            },
            "console_html_verified_at": {
                **_NULLABLE_DATETIME,
                "description": "Time the Go console was last verified.",
            },
            "console_html_degraded": {
                "type": "boolean",
                "description": (
                    "True when Go console values were carried forward from an earlier check."
                ),
            },
            "models": {
                "type": "object",
                "description": "Tracked models keyed by normalised model key.",
                "additionalProperties": {"$ref": "#/$defs/model"},
            },
        },
        "$defs": {
            "source": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "url"],
                "properties": {
                    "name": {"type": "string"},
                    "url": {"type": "string", "format": "uri"},
                    "license": {"type": "string"},
                    "license_url": {"type": "string", "format": "uri"},
                },
            },
            "model": {
                "type": "object",
                "additionalProperties": False,
                "required": list(_MODEL_PROPERTIES),
                "properties": _MODEL_PROPERTIES,
            },
        },
    }


def build_llms_txt(settings: Settings) -> str:
    """Return the concise llms.txt guide linking to the public resources."""
    base = settings.base_url
    source_lines = "\n".join(
        f"- [{source['name']}]({source['url']})"
        + (f" ({source['license']})" if "license" in source else "")
        for source in SOURCES
    )
    return f"""# {settings.feed_title}

> {PAGE_DESCRIPTION}

{UPDATE_CADENCE} `updated_at` is the timestamp of the latest published change.

## Resources

- [Status page]({base}/): HTML status page with **Recent changes** and model tables.
- [JSON snapshot]({base}/deals.json): machine-readable snapshot of all tracked models.
- [JSON Schema]({base}/{SCHEMA_FILENAME}): field types, allowed values and descriptions.
- [Atom feed]({base}/feed.xml): **Recent changes** entries.
- [Source code]({REPO_URL}): monitor implementation.

## Sources

{source_lines}

## Rights

{RIGHTS_STATEMENT}
"""


def build_structured_data(snapshot: Snapshot, settings: Settings) -> dict[str, Any]:
    """Return factual schema.org website and dataset metadata for the status page."""
    base = settings.base_url
    website_id = f"{base}/#website"
    return {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": website_id,
                "name": settings.feed_title,
                "url": f"{base}/",
                "description": PAGE_DESCRIPTION,
                "inLanguage": "en",
            },
            {
                "@type": "Dataset",
                "@id": f"{base}/#dataset",
                "name": f"{settings.feed_title} snapshot",
                "description": PAGE_DESCRIPTION,
                "url": f"{base}/",
                "dateModified": snapshot["updated_at"],
                "isAccessibleForFree": True,
                "inLanguage": "en",
                "isPartOf": {"@id": website_id},
                "creator": {
                    "@type": "Person",
                    "name": "Charles Roper",
                    "url": "https://charlesroper.com/",
                },
                "distribution": [
                    {
                        "@type": "DataDownload",
                        "name": "JSON snapshot",
                        "encodingFormat": "application/json",
                        "contentUrl": f"{base}/deals.json",
                    },
                    {
                        "@type": "DataDownload",
                        "name": "Atom feed",
                        "encodingFormat": "application/atom+xml",
                        "contentUrl": f"{base}/feed.xml",
                    },
                ],
                "isBasedOn": [source["url"] for source in SOURCES],
                "keywords": [
                    "OpenCode Go",
                    "monthly allowances",
                    "Estimated requests",
                    "model pricing",
                    "free models",
                    "Arena score",
                    "Epoch ECI",
                ],
            },
        ],
    }


def build_structured_data_json(snapshot: Snapshot, settings: Settings) -> str:
    """Return compact JSON-LD safe to embed in an HTML script data block."""
    return json.dumps(
        build_structured_data(snapshot, settings),
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("<", "\\u003c")
