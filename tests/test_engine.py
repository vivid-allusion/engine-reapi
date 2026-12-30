import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine_reapi import Engine, InputFile  # noqa: E402
from engine_reapi.transport import ProviderError  # noqa: E402

MP4 = b"\x00\x00\x00\x18ftypmp42clip"
CREATED = 1794700000


class Fake:
    def __init__(self, fail=None):
        self.posts, self.fail = [], fail

    def request_json(self, method, path, payload=None, *, headers=None, params=None):
        if method == "POST":
            assert path == "videos/generations"
            self.posts.append(payload)
            return {"id": "task_1", "status": "processing", "created_at": CREATED}
        assert path == "tasks/task_1"
        if self.fail:
            return {"id": "task_1", "status": "failed", "error": {"message": self.fail}}
        return {"id": "task_1", "created_at": CREATED, "status": "completed",
                "output": {"video_urls": ["https://cdn.invalid/a.mp4"]}}

    def download(self, url):
        return MP4


def run(model, params, item, tmp_path, monkeypatch, fake=None):
    fake = fake or Fake()
    monkeypatch.setattr(Engine, "_client", lambda _self: fake)
    profile = {"platform": "reapi", "endpoint": model, "media_type": "video",
               "parameters": params, "poll_interval": 0}
    return Engine(profile, tmp_path / "out", api_key="k").run([item]), fake


def item(tmp_path, **kw):
    return InputFile(path=tmp_path / "s.md", prompt=kw.pop("prompt", "a fox"), **kw)


def test_start_and_end_frame_then_reference_slots(tmp_path, monkeypatch):
    out, fake = run("doubao-seedance-2.5-face", {"size": "9:16"},
                    item(tmp_path, reference_urls=["a.png", "b.png"]), tmp_path, monkeypatch)
    assert out[0].status == "ok"
    body = fake.posts[0]
    assert body["image_with_roles"] == [{"url": "a.png", "role": "first_frame"},
                                        {"url": "b.png", "role": "last_frame"}]
    assert body["size"] == "9:16" and body["model"] == "doubao-seedance-2.5-face"
    refs = {"reference_images": ["i.png"], "reference_videos": ["v.mp4"], "reference_audios": ["s.mp3"]}
    _, fake = run("seedance-2.5-pr", {}, item(tmp_path, references=refs), tmp_path, monkeypatch)
    assert (fake.posts[0]["image_urls"], fake.posts[0]["video_urls"], fake.posts[0]["audio_urls"]) == (
        ["i.png"], ["v.mp4"], ["s.mp3"])


def test_magi_sends_the_model_id_that_fits_the_file(tmp_path, monkeypatch):
    def sent(params=None, **kw):
        out, fake = run("magi-2-5", params or {}, item(tmp_path, **kw), tmp_path, monkeypatch)
        assert out[0].status == "ok"
        return fake.posts[0]

    body = sent({"duration": "30", "generate_audio": "false", "seed": "7"})
    assert body == {"model": "magi-2-5-text-to-video", "prompt": "a fox", "duration": 30,
                    "generate_audio": False, "seed": 7}
    body = sent(reference_urls=["a.png", "b.png"], references={"reference_images": []})
    assert (body["model"], body["image_urls"]) == ("magi-2-5-image-to-video", ["a.png", "b.png"])
    assert "image_with_roles" not in body
    refs = {"reference_images": ["i.png"], "reference_videos": ["v.mp4"], "reference_audios": ["s.mp3"]}
    body = sent(references=refs)
    assert body["model"] == "magi-2-5-reference-to-video"
    assert (body["image_urls"], body["video_urls"], body["audio_urls"]) == (["i.png"], ["v.mp4"], ["s.mp3"])


def test_magi_refuses_a_start_picture_together_with_references(tmp_path, monkeypatch):
    out, fake = run("magi-2-5", {}, item(tmp_path, reference_urls=["a.png"],
                    references={"reference_images": ["i.png"]}), tmp_path, monkeypatch)
    assert out[0].status != "ok" and fake.posts == []
    assert "start picture" in out[0].error_msg and "references" in out[0].error_msg


def test_a_draft_is_stamped_and_its_final_sends_only_what_reapi_allows(tmp_path, monkeypatch):
    out, fake = run("seedance-2.5-pr", {"draft": True, "resolution": "720p"}, item(tmp_path),
                    tmp_path, monkeypatch)
    assert fake.posts[0]["draft"] is True and fake.posts[0]["resolution"] == "480p"
    assert out[0].metadata["draft_task"] == {"id": "task_1", "created_at": CREATED,
                                             "expires_at": CREATED + 7 * 86400}
    final = item(tmp_path, prompt="", metadata={"draft_task_id": "task_1"})
    _, fake = run("seedance-2.5-pr", {"resolution": "1080p", "duration": 5, "generate_audio": True,
                                      "output_format": "mov"}, final, tmp_path, monkeypatch)
    assert fake.posts[0] == {"model": "seedance-2.5-pr", "draft_task_id": "task_1",
                             "resolution": "1080p", "output_format": "mov"}


def test_eco_is_never_sent_a_draft(tmp_path, monkeypatch):
    out, fake = run("doubao-seedance-2.5-eco", {"draft": True}, item(tmp_path), tmp_path, monkeypatch)
    assert out[0].status == "error" and "cannot make a draft" in out[0].error_msg
    assert fake.posts == []


def test_a_failed_task_and_a_refused_request_name_reapis_reason(tmp_path, monkeypatch):
    out, _ = run("doubao-seedance-2.5-face", {}, item(tmp_path), tmp_path, monkeypatch,
                 Fake(fail="rejected by moderation"))
    assert "rejected by moderation" in out[0].error_msg

    class Refuses(Fake):
        def request_json(self, *a, **k):
            raise ProviderError(400, "resolution '480p' is not available", {"error": {"message": "x"}})

    out, _ = run("doubao-seedance-2.5-eco", {"resolution": "480p"}, item(tmp_path), tmp_path,
                 monkeypatch, Refuses())
    assert "480p" in out[0].error_msg


def test_a_reference_that_cannot_be_downloaded_fails_only_its_take(tmp_path, monkeypatch):
    msg = "Failed to download image url https://x.invalid/r.png: 403 Forbidden, the resource is not allowed"
    out, _ = run("doubao-seedance-2.5-face", {}, item(tmp_path), tmp_path, monkeypatch, Fake(fail=msg))
    assert "could not download" in out[0].error_msg and "reference" in out[0].error_msg
    from engine_reapi.transport import classify_error
    assert classify_error(ProviderError(400, "failed to download the image from u, http status 403 Forbidden")) == "other"
    assert classify_error(ProviderError(403, "forbidden")) == "fatal"


def test_trim_mp4_drops_bytes_after_the_last_box():
    import struct
    from engine_reapi.outputs import trim_mp4
    box = struct.pack(">I", 12) + b"ftyp" + b"isom"
    assert trim_mp4(box + b"/media/x.mp4") == box


class ImageFake(Fake):
    def request_json(self, method, path, payload=None, *, headers=None, params=None):
        if method == "POST":
            assert path == "images/generations"
            self.posts.append(payload)
            return {"id": "task_1", "status": "processing"}
        return {"id": "task_1", "status": "completed", "output": {"image_urls": ["https://cdn.invalid/a.png"]}}

    def download(self, url):
        return b"\x89PNG\r\n\x1a\nimage"


def test_an_image_model_sends_its_pictures_mode_and_nested_fields(tmp_path, monkeypatch):
    def sent(model, params, urls=()):
        out, fake = run(model, params, item(tmp_path, reference_urls=list(urls)), tmp_path, monkeypatch, ImageFake())
        assert out[0].status == "ok" and out[0].path.suffix == ".png"
        return fake.posts[0]

    assert sent("flux-3.1-image", {"mode": "fast"}, ["a.png", "b.png"]) == {
        "model": "flux-3.1-image", "mode": "fast", "prompt": "a fox", "image_urls": ["a.png", "b.png"]}
    assert sent("minimax-h3-image", {}, ["a.png"])["images"] == ["a.png"]
    assert sent("qwen-image-2", {}, ["a.png"])["image_url"] == "a.png"
    body = sent("doubao-seedream-5-5", {"optimize_prompt_options.mode": "standard",
                                        "layer_decomposition_options.max_images": "30"}, ["a.png"])
    assert body["optimize_prompt_options"] == {"mode": "standard"} and body["image"] == ["a.png"]
    assert body["layer_decomposition_options"] == {"max_images": 30}
    assert sent("mj-v7", {"speed": "turbo"}) == {
        "model": "mj-v7", "model_params": {"speed": "turbo"}, "prompt": "a fox"}
