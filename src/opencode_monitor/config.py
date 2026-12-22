"""Settings and environment variable overrides."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Settings:
    """Run settings. Every field can be overridden by an environment variable."""

    models_api_url: str
    epoch_eci_csv_url: str
    arena_dataset_tree_url: str
    arena_dataset_resolve_url: str
    arena_sitemap_url: str
    console_go_url: str
    public_base_url: str
    feed_title: str
    history_limit: int
    data_dir: Path
    public_dir: Path

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Settings:
        """Build settings from ``os.environ`` (or an injected env mapping)."""
        e = os.environ if env is None else env
        return cls(
            models_api_url=e.get("MODELS_API_URL", "https://models.dev/api.json"),
            epoch_eci_csv_url=e.get("EPOCH_ECI_CSV_URL", "https://epoch.ai/data/eci_scores.csv"),
            arena_dataset_tree_url=e.get(
                "ARENA_DATASET_TREE_URL",
                "https://huggingface.co/api/datasets/lmarena-ai/"
                "leaderboard-dataset/tree/main/webdev",
            ),
            arena_dataset_resolve_url=e.get(
                "ARENA_DATASET_RESOLVE_URL",
                "https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/resolve/main",
            ),
            arena_sitemap_url=e.get("ARENA_SITEMAP_URL", "https://arena.ai/sitemap-models.xml"),
            console_go_url=e.get("CONSOLE_GO_URL", "https://opencode.ai/console/go"),
            public_base_url=e.get(
                "PUBLIC_BASE_URL", "https://example.github.io/opencode-deals-monitor"
            ),
            feed_title=e.get("FEED_TITLE", "OpenCode Go Deals Monitor"),
            history_limit=int(e.get("HISTORY_LIMIT", "30")),
            data_dir=Path(e.get("DATA_DIR", "data")),
            public_dir=Path(e.get("PUBLIC_DIR", "public")),
        )

    @property
    def base_url(self) -> str:
        return self.public_base_url.rstrip("/")

    @property
    def state_path(self) -> Path:
        return self.data_dir / "state.json"

    @property
    def history_path(self) -> Path:
        return self.data_dir / "history.json"

    @property
    def feed_path(self) -> Path:
        return self.public_dir / "feed.xml"

    @property
    def html_path(self) -> Path:
        return self.public_dir / "index.html"

    @property
    def icon_path(self) -> Path:
        return self.public_dir / "icon.png"

    @property
    def fonts_dir(self) -> Path:
        return self.public_dir / "fonts"

    @property
    def deals_path(self) -> Path:
        return self.public_dir / "deals.json"

    @property
    def schema_path(self) -> Path:
        return self.public_dir / "deals.schema.json"

    @property
    def llms_path(self) -> Path:
        return self.public_dir / "llms.txt"

    @property
    def social_card_path(self) -> Path:
        return self.public_dir / "social-card.png"

    @property
    def robots_path(self) -> Path:
        return self.public_dir / "robots.txt"

    @property
    def sitemap_path(self) -> Path:
        return self.public_dir / "sitemap.xml"
