import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine_reapi import metadata  # noqa: E402
from engine_reapi.catalog import load_catalog  # noqa: E402


def test_the_models_are_async_and_only_face_and_pr_draft():
    specs = {s.model: s for s in load_catalog().specs()}
    seedance = {"doubao-seedance-2.5-face", "doubao-seedance-2.5-eco", "seedance-2.5-pr"}
    assert set(specs) == seedance | {"magi-2-5"}
    assert specs["magi-2-5"].label == "MAGI-2.5 (reAPI)" and not specs["magi-2-5"].draft_mode
    assert set(specs["magi-2-5"].wire_ids) == {"text", "image", "reference"}
    for model in seedance:
        spec = specs[model]
        assert spec.mode == "async"
        assert "Seedance 2.5" in spec.label
        assert spec.draft_mode == (not model.endswith("eco"))


def test_identity():
    assert (metadata.PLATFORM, metadata.API_KEY_ENV_VAR) == ("reapi", "REAPI_API_KEY")
