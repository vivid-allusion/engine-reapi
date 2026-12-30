import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine_reapi import metadata  # noqa: E402
from engine_reapi.catalog import load_catalog  # noqa: E402


def test_the_models_are_async_and_only_face_and_pr_draft():
    specs = {s.model: s for s in load_catalog().specs() if s.category == "VID"}
    seedance = {"doubao-seedance-2.5-face", "doubao-seedance-2.5-eco", "seedance-2.5-pr"}
    others = set("""
enhance-video-1.0 flux-3-video flux-3.1-video gemini-omni gemini-omni-1-1 gemini-omni-1-2 grok-imagine-1.0-video
grok-imagine-video-1.5-beta grok-imagine-video-1.5-official happyhorse-1-1 happyhorse-1.0 happyhorse-1.0-official
happywan happywan-prime kling-3-0 kling-3-0-turbo kling-4-0 kling-4-0-flash kling-4-5-preview
kling-v2-6-motion-control kling-v3-motion-control magi-2 minimax-h3 minimax-h3-lite minimax-h3-max muse-video
muse-video-2 music-video-1-0 pixverse-v6 pixverse-v6-max pixverse-v7 reapi-video-1 seedance-2-5-flash seedance-2-6
seedance-2-6-flash seedance-2.5-flash-pr doubao-seedance-2.0-eco doubao-seedance-2.0-eco-mini
doubao-seedance-2.0-face doubao-seedance-2.0-fast-face seedance-2.0-fast-pr seedance-2.0-mini seedance-2.0-mini-pr
seedance-2.0-pr topaz-video-upscaler veo3.1-fast veo3.1-fast-official veo3.1-lite veo3.1-quality
veo3.1-quality-official video-background-remover video-background-remover-pro viduq3-pro viduq3-turbo viduq4-preview
wan3.0-video wan3.0-video-prime
    """.split())
    assert set(specs) == seedance | {"magi-2-5"} | others
    assert specs["magi-2-5"].label == "MAGI-2.5 (reAPI)" and not specs["magi-2-5"].draft_mode
    assert set(specs["magi-2-5"].wire_ids) == {"text", "image", "reference"}
    for model in seedance:
        spec = specs[model]
        assert spec.mode == "async"
        assert "Seedance 2.5" in spec.label
        assert spec.draft_mode == (not model.endswith("eco"))


def test_every_image_model_is_an_async_img_entry_with_its_own_label():
    specs = [s for s in load_catalog().specs() if s.category == "IMG"]
    assert len(specs) == 64
    assert all(s.mode == "async" and s.kind == "image" and s.label.endswith(" (reAPI)") for s in specs)
    assert len({s.label for s in specs}) == len(specs)
    models = {s.model: s for s in specs}
    assert "mj-v7-variation" not in models and "midjourney-video" not in models
    assert set(models["mj-v7"].params) == {"speed"} and models["mj-v7"].payload_style == "model_params"
    assert models["flux-3.1-image"].params["mode"]["default"] == "quality"
    assert "mode" not in models["gpt-image-2"].params and "index" not in models["midjourney-v9"].params


def test_identity():
    assert (metadata.PLATFORM, metadata.API_KEY_ENV_VAR) == ("reapi", "REAPI_API_KEY")
