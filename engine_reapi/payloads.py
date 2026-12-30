"""Request-body construction — pure functions, no I/O.

Split out of ``engine.py`` so the mapping from (profile, catalogue entry, input
file) to a provider request is testable on its own.

The rules, all of them learned from a provider rejecting a payload:

* a profile parameter the endpoint does not declare is dropped **with a visible
  warning** — the provider's per-field message is easy to miss in a batch;
* an unset value (``""``, nothing, an empty list) is omitted, never sent: an
  empty ``negative_prompt`` is a different request from no negative prompt;
* media goes where reAPI's reference puts it: the catalogue entry's ``files``
  names the field for each picture and slot; without one, the primary pictures
  are ``image_with_roles`` first/last frame and the slots ``image_urls``,
  ``video_urls``, ``audio_urls``; more than a start and end picture refuses.
"""

from __future__ import annotations

from typing import Any

from .catalog import NON_PAYLOAD_KEYS, PROMPT_KEY, EndpointSpec
from .datatypes import EngineError, InputFile

_TRUE = {"true", "yes", "1", "on"}
_FALSE = {"false", "no", "0", "off"}


def compose_prompt(profile: dict, item: InputFile) -> str:
    """``prompt_prefix`` + the file's prompt + ``prompt_suffix``, trimmed."""
    prefix = profile.get("prompt_prefix", "") or ""
    suffix = profile.get("prompt_suffix", "") or ""
    return f"{prefix}{item.prompt}{suffix}".strip()


def build_input(
    profile: dict,
    spec: EndpointSpec,
    params: dict,
    prompt: str,
    item: InputFile,
) -> tuple[dict, list[str]]:
    """Build the provider's request body for one input file.

    Returns the body and any advisory warnings. Raises ``EngineError`` only for
    a request that cannot be made honestly (media where the model takes none,
    two URLs where one is allowed).
    """
    warnings: list[str] = []
    payload: dict[str, Any] = {}

    for key, value in params.items():
        if (key in NON_PAYLOAD_KEYS and key not in spec.params) or key == PROMPT_KEY:
            continue
        if is_unset(value):
            continue
        if spec.known and not spec.declares(key):
            warnings.append(
                f"{spec.model} does not declare '{key}' — dropped "
                f"(the provider would reject it)"
            )
            continue
        head, dot, tail = key.partition(".")
        if dot:
            payload.setdefault(head, {})[tail] = encode_param(key, value, spec)
        else:
            payload[key] = encode_param(key, value, spec)
    if spec.payload_style == "model_params" and payload:
        payload = {"model_params": payload}

    if prompt and not spec.prompt_never:
        payload[PROMPT_KEY] = prompt

    _add_media(payload, profile, spec, item)
    _add_duration(payload, profile, spec, item, warnings)
    return payload, warnings


def is_unset(value: Any) -> bool:
    """True for a value that means "not set" rather than a real input."""
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    if isinstance(value, (list, dict, tuple)) and not value:
        return True
    return False


def encode_param(key: str, value: Any, spec: EndpointSpec) -> Any:
    """Coerce one scalar parameter to the type its catalogue entry declares."""
    if spec.is_list_param(key) and isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    param_type = spec.param_type(key)
    if param_type == "integer":
        return _to_int(value)
    if param_type == "number":
        return _to_float(value)
    if param_type == "boolean":
        return _to_bool(value)
    if param_type == "select" and str(value).isdigit():
        return int(value)  # reAPI rejects "8" where it lists 8
    if param_type == "text" and not isinstance(value, str):
        return str(value)
    return value


#: The declared slots a Video Generator fills, and the reAPI field each goes to.
_SLOT_FIELDS = {
    "reference_images": "image_urls",
    "reference_videos": "video_urls",
    "reference_audios": "audio_urls",
}
_FRAME_ROLES = ("first_frame", "last_frame")
_OBJECT_FIELDS = {"image_references", "video_references", "audio_references"}
_CONTENT_SLOTS = {
    "reference_images": ("image_url", "reference_image"),
    "reference_videos": ("video_url", "reference_video"),
    "reference_audios": ("audio_url", "reference_audio"),
}


def _add_media(payload: dict, profile: dict, spec: EndpointSpec, item: InputFile) -> None:
    urls = list(item.reference_urls)
    refs = {slot: list(u) for slot, u in (item.references or {}).items() if u}
    if spec.kind == "image":
        if urls and not spec.image_url_param:
            raise EngineError(f"{spec.model} takes no picture; {item.path.name} has one")
        if urls:
            _put(payload, spec, item, spec.image_url_param, urls)
        return
    if spec.wire_ids:
        _add_media_by_wire_id(payload, spec, item, urls, refs)
        return
    files = spec.files or {"start": "image_with_roles", "end": "image_with_roles"}
    most = 2 if "end" in files or "content" in files else 1
    if len(urls) > most:
        raise EngineError(
            f"{spec.model} takes at most {most} start/end picture(s); "
            f"{item.path.name} carries {len(urls)} links"
        )
    if "content" in files:
        _add_content(payload, urls, refs)
        return
    if urls:
        start = files.get("start")
        if not start:
            raise EngineError(f"{spec.model} takes no start picture; {item.path.name} has one")
        if start == "image_with_roles":
            payload[start] = [{"url": u, "role": r} for u, r in zip(urls, _FRAME_ROLES)]
        elif len(urls) == 1:
            _put(payload, spec, item, start, urls)
        else:
            start = files.get("start_with_end", start)
            if start == files["end"]:
                _put(payload, spec, item, start, urls)
            else:
                _put(payload, spec, item, start, urls[:1])
                _put(payload, spec, item, files["end"], urls[1:])
    for slot, slot_urls in refs.items():
        _put(payload, spec, item, files.get(slot, _SLOT_FIELDS.get(slot, slot)), slot_urls)


def _put(payload: dict, spec: EndpointSpec, item: InputFile, key: str, urls: list) -> None:
    """Write ``urls`` to one reAPI field, in the shape its name says it takes."""
    if key in payload:
        raise EngineError(
            f"{spec.model} cannot take a start picture together with reference pictures; "
            f"{item.path.name} has both"
        )
    if key == "image_with_roles":
        payload[key] = [{"url": u, "role": "reference_image"} for u in urls]
    elif key in _OBJECT_FIELDS:
        payload[key] = [{"url": u} for u in urls]
    elif not key.endswith(("_url", "_frame", "_frame_image")):
        payload[key] = list(urls)
    elif len(urls) == 1:
        payload[key] = urls[0]
    else:
        raise EngineError(f"{spec.model} takes one {key}; {item.path.name} carries {len(urls)}")


def _add_content(payload: dict, urls: list, refs: dict) -> None:
    """Native content blocks: the prompt and every file, each with its role."""
    blocks = [{"type": "text", "text": payload.pop(PROMPT_KEY, "")}]
    media = [("image_url", role, url) for role, url in zip(_FRAME_ROLES, urls)]
    for slot, slot_urls in refs.items():
        kind, role = _CONTENT_SLOTS[slot]
        media += [(kind, role, url) for url in slot_urls]
    blocks += [{"type": kind, kind: {"url": url}, "role": role} for kind, role, url in media]
    payload["content"] = blocks


def _add_media_by_wire_id(
    payload: dict, spec: EndpointSpec, item: InputFile, urls: list, refs: dict
) -> None:
    """A model with one reAPI id per way of working: send the id that fits the file."""
    if len(urls) > 2:
        raise EngineError(
            f"{spec.model} takes a start and an end picture; {item.path.name} carries {len(urls)} links"
        )
    if urls and refs:
        raise EngineError(
            f"{spec.model} cannot take a start picture together with references; "
            f"{item.path.name} has both — keep the start picture or the references"
        )
    way = "image" if urls else "reference" if refs else "text"
    payload["model"] = spec.wire_ids[way]
    if urls:
        payload["image_urls"] = urls
    for slot, slot_urls in refs.items():
        payload[_SLOT_FIELDS.get(slot, slot)] = slot_urls


def _add_duration(
    payload: dict, profile: dict, spec: EndpointSpec, item: InputFile, warnings: list[str]
) -> None:
    duration = item.metadata.get("duration")
    if duration is None:
        return
    key = str(profile.get("duration_param_name") or spec.duration_param_name or "duration_seconds")
    if spec.known and not spec.declares(key):
        warnings.append(
            f"{spec.model} takes no '{key}' input — the output keeps the source length"
        )
        return
    payload[key] = encode_param(key, duration, spec)


def _to_int(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return value


def _to_float(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return value


def _to_bool(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    token = str(value).strip().lower()
    if token in _TRUE:
        return True
    if token in _FALSE:
        return False
    return value
