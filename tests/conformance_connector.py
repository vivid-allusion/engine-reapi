"""What the conformance suite needs from reAPI: its task envelopes, faked."""

from __future__ import annotations

from engine_conformance import Behaviours, Call, Connector, Provider


class ReapiConnector(Connector):
    package = "engine_reapi"

    entries = {"prompt_optional": "VID-Models/doubao-seedance-2.5-face.toml"}

    provider_modules = ()
    supports_polling = True

    def install(self, monkeypatch, behaviours: Behaviours) -> Provider:
        provider = Provider()
        state = {"submit": list(behaviours.submit_errors)}

        class FakeClient:
            def request_json(self, method, path, payload=None, *, headers=None, params=None):
                if method == "GET":
                    provider.calls.append(Call(kind="poll", path=path))
                    if behaviours.poll_error is not None:
                        raise behaviours.poll_error
                    statuses = behaviours.poll_statuses
                    index = min(state.get("polls", 0), len(statuses) - 1)
                    state["polls"] = state.get("polls", 0) + 1
                    status = {"succeeded": "completed"}.get(statuses[index], statuses[index])
                    record = {"id": "task-1", "status": status}
                    if status == "completed":
                        record["output"] = {"video_urls": list(behaviours.result_urls[:1])}
                    return record

                provider.calls.append(Call(kind="submit", payload=payload, path=path))
                if behaviours.submit_error is not None:
                    raise behaviours.submit_error
                if state["submit"]:
                    raise state["submit"].pop(0)
                return {"id": "task-1", "status": "processing"}

            def download(self, url):
                provider.downloads.append(url)
                provider.calls.append(Call(kind="download", url=url))
                if behaviours.download_error is not None:
                    raise behaviours.download_error
                return behaviours.result_bytes

        fake = FakeClient()
        monkeypatch.setattr(self.engine_class(), "_client", lambda _self: fake)
        return provider
