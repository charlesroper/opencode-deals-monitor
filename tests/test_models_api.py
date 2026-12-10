"""models_api tests against the captured live fixture."""

from __future__ import annotations

import json
from pathlib import Path

from opencode_monitor.models_api import parse_models_api

FIXTURE = Path(__file__).parent / "fixtures" / "models.dev.json"


def _load() -> dict:
    with FIXTURE.open(encoding="utf-8") as fh:
        return json.load(fh)


def test_parses_both_providers() -> None:
    models = parse_models_api(_load())
    assert models, "fixture should yield models"
    providers = {p for model in models.values() for p in model.providers}
    assert providers <= {"opencode-go", "opencode"}
    assert any(model.providers == ("opencode-go",) for model in models.values())
    assert any("opencode" in model.providers for model in models.values())


def test_glm_53_fields() -> None:
    models = parse_models_api(_load())
    glm = models.get("glm53")
    assert glm is not None, "GLM-5.3 should normalise to glm53"
    assert glm.id == "glm-5.3"
    assert glm.name == "GLM-5.3"
    assert glm.context_limit == 1_000_000
    assert glm.output_limit == 131_072
    assert glm.input_cost_per_m == 1.4
    assert glm.output_cost_per_m == 4.4
    assert glm.is_free is False


def test_free_models_flagged() -> None:
    models = parse_models_api(_load())
    free_models = {key for key, model in models.items() if model.is_free}
    assert "beamfree" in free_models  # id ends with -free and costs are zero
    paid = {key for key, model in models.items() if not model.is_free}
    assert "glm53" in paid


def test_model_in_both_providers_records_both() -> None:
    payload = {
        "opencode-go": {
            "models": {
                "shared": {
                    "id": "shared",
                    "name": "Shared",
                    "limit": {"context": 10, "output": 5},
                    "cost": {"input": 1, "output": 2},
                }
            }
        },
        "opencode": {
            "models": {
                "shared": {
                    "id": "shared",
                    "name": "Shared",
                    "limit": {"context": 99, "output": 99},
                    "cost": {"input": 9, "output": 9},
                }
            }
        },
    }
    models = parse_models_api(payload)
    assert models["shared"].providers == ("opencode-go", "opencode")
    # opencode-go fields win.
    assert models["shared"].context_limit == 10
    assert models["shared"].input_cost_per_m == 1


def test_missing_cost_and_limit_fields() -> None:
    payload = {"opencode-go": {"models": {"bare": {"id": "bare", "name": "Bare"}}}}
    model = parse_models_api(payload)["bare"]
    assert model.context_limit is None
    assert model.output_limit is None
    assert model.input_cost_per_m is None
    assert model.output_cost_per_m is None
    assert model.is_free is False


def test_non_object_payload_rejected() -> None:
    import pytest

    with pytest.raises(ValueError, match="not a JSON object"):
        parse_models_api(["nope"])


def test_canonical_model_id_parsed() -> None:
    payload = {
        "opencode-go": {
            "models": {
                "glm-5.3": {
                    "id": "glm-5.3",
                    "name": "GLM-5.3",
                    "canonical_model_id": "zhipuai/glm-5.3",
                }
            }
        }
    }
    assert parse_models_api(payload)["glm53"].canonical_model_id == "zhipuai/glm-5.3"


def test_artificial_analysis_slug() -> None:
    from opencode_monitor.models import artificial_analysis_url

    assert artificial_analysis_url("GLM-5.3") == "https://artificialanalysis.ai/models/glm-5-3"
    assert (
        artificial_analysis_url("DeepSeek V4.1 Flash 1017")
        == "https://artificialanalysis.ai/models/deepseek-v4-1-flash-1017"
    )
    assert (
        artificial_analysis_url("LongCat 2.5 Free")
        == "https://artificialanalysis.ai/models/longcat-2-5-free"
    )


def test_numeric_plan_value() -> None:
    from opencode_monitor.models import numeric_plan_value

    assert numeric_plan_value("$1,000") == 1000
    assert numeric_plan_value(None) == float("-inf")
    assert numeric_plan_value("$∞") == float("inf")
    assert numeric_plan_value("$15") < numeric_plan_value("$60") < numeric_plan_value("$∞")


def test_opencode_model_url() -> None:
    from opencode_monitor.models import opencode_model_url

    assert (
        opencode_model_url("deepseek/deepseek-v4.1-flash")
        == "https://opencode.ai/data/deepseek/deepseek-v4-1-flash"
    )
    assert opencode_model_url("zhipuai/glm-5.3") == "https://opencode.ai/data/zhipuai/glm-5-3"
    assert opencode_model_url("tencent/hy4") == "https://opencode.ai/data/tencent/hy4"
    assert opencode_model_url(None) is None
    assert opencode_model_url("no-slash") is None


def test_deprecated_model_flagged() -> None:
    payload = {
        "opencode-go": {
            "models": {
                "old-model": {"id": "old-model", "name": "Old Model", "status": "deprecated"},
                "new-model": {"id": "new-model", "name": "New Model"},
            }
        }
    }
    models = parse_models_api(payload)
    assert models["oldmodel"].is_deprecated is True
    assert models["newmodel"].is_deprecated is False


def test_deprecated_in_any_provider_flagged() -> None:
    payload = {
        "opencode-go": {"models": {"old-model": {"id": "old-model", "name": "Old Model"}}},
        "opencode": {
            "models": {
                "old-model": {"id": "old-model", "name": "Old Model", "status": "deprecated"}
            }
        },
    }
    models = parse_models_api(payload)
    assert models["oldmodel"].providers == ("opencode-go", "opencode")
    assert models["oldmodel"].is_deprecated is True


def test_brave_ai_url() -> None:
    from opencode_monitor.models import brave_ai_url

    url = brave_ai_url("Icy Model")
    assert url.startswith("https://search.brave.com/ask?q=")
    assert "What+is+Icy+Model%3F" in url
    assert "OpenCode+announcements+and+changelog" in url
    assert "broad+community+opinion" in url
    assert "Cite+sources" in url


def test_google_ai_url() -> None:
    from urllib.parse import parse_qs, urlparse

    from opencode_monitor.models import brave_ai_url, google_ai_url

    url = google_ai_url("Icy Model")
    assert url.startswith("https://www.google.com/search?udm=50&q=")
    assert "What+is+Icy+Model%3F" in url
    assert "OpenCode+announcements+and+changelog" in url
    assert "broad+community+opinion" in url
    assert "Cite+sources" in url
    # udm=50 selects Google AI Mode; destinations share the identical prompt.
    query = parse_qs(urlparse(url).query)
    assert query["udm"] == ["50"]
    brave_prompt = parse_qs(urlparse(brave_ai_url("Icy Model")).query)["q"]
    assert query["q"] == brave_prompt
