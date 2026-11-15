import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine_reapi import metadata  # noqa: E402
from engine_reapi.catalog import load_catalog  # noqa: E402


def test_the_three_models_are_async_and_only_face_and_pr_draft():
    specs = {s.model: s for s in load_catalog().specs()}
    assert set(specs) == {"doubao-seedance-2.5-face", "doubao-seedance-2.5-eco", "seedance-2.5-pr"}
    for model, spec in specs.items():
        assert spec.mode == "async"
        assert "Seedance 2.5" in spec.label
        assert spec.draft_mode == (not model.endswith("eco"))


def test_identity():
    assert (metadata.PLATFORM, metadata.API_KEY_ENV_VAR) == ("reapi", "REAPI_API_KEY")
