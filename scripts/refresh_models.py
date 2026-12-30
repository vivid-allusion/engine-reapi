"""Write one endpoint TOML and standby YAML per video model id on reAPI's pages.

    python scripts/refresh_models.py [--pages <folder of llms.txt pages>]

Without ``--pages`` the pages are fetched from reapi.ai. The list is rewritten
whole: a model that is gone from the pages loses its two files.
"""

import argparse
import json
import re
import ssl
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "engine_reapi"
TOMLS = ROOT / "endpoints" / "VID-Models"
STANDBY = ROOT / "profiles" / "standby" / "VID"
INDEX = "https://reapi.ai/llms.txt"

#: Entries made by hand, never written or removed here; their pages are skipped.
KEEP_PAGES = {"seedance-2-5", "magi-2-5"}
KEEP_FILES = {"doubao-seedance-2.5-face", "doubao-seedance-2.5-eco", "seedance-2.5-pr", "magi-2.5"}

#: Choices a page gives only in prose. Kling 4.5's aspect_ratio stays out: it has
#: a start value, which would be sent with pictures, where reAPI rejects it.
PROSE_CHOICES = {
    "pixverse-v7": {
        "resolution": ["480p", "720p", "1080p", "2k"],
        "aspect_ratio": ["16:9", "4:3", "3:2", "21:9", "1:1", "9:16", "3:4", "2:3", "auto"],
    },
    "kling-4-5-preview": {"resolution": ["480p", "1080p"]},
    "seedance-2-5-flash": {
        "resolution": ["480p", "720p"],
        "ratio": ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9", "adaptive"],
        "omni_reference_task_type": ["generate", "edit"],
    },
}

# Where the docs differ from what the page's field list suggests.
_LONE_PICTURE_APART = {
    "start": "image_urls", "start_with_end": "first_frame_image", "end": "last_frame_image",
}
# A bare image_urls picture can be taken as the opening frame here, so references carry a role.
_ROLE_REFERENCES = {"reference_images": "image_with_roles"}
FILES = {
    **dict.fromkeys((
        "kling-4-0", "wan3.0-video", "viduq4-preview", "gemini-omni-1-2",
        "doubao-seedance-2.0-face", "doubao-seedance-2.0-eco", "seedance-2.0-pr",
        "doubao-seedance-2.0-eco-mini", "seedance-2.0-mini-pr",
    ), _ROLE_REFERENCES),
    "flux-3-video": {"end": "image_urls"},
    "pixverse-v6": _LONE_PICTURE_APART,
    "veo3.1-fast": _LONE_PICTURE_APART,
    "veo3.1-quality": _LONE_PICTURE_APART,
    "veo3.1-lite": _LONE_PICTURE_APART,
    "seedance-2.0-mini": {
        "start": "first_frame_url", "end": "last_frame_url",
        "reference_images": "reference_image_urls", "reference_videos": "reference_video_urls",
        "reference_audios": "reference_audio_urls",
    },
}

SLOTS = {
    "reference_images": ("image_references", "img_references", "reference_image_urls",
                         "reference_images", "image_urls"),
    "reference_videos": ("video_references", "reference_video_urls", "reference_videos",
                         "video_urls", "video_url"),
    "reference_audios": ("audio_references", "reference_audio_urls", "reference_audios",
                         "reference_audio", "audio_urls", "audio_url"),
}


def fetch(url):
    try:
        import certifi

        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        context = ssl.create_default_context()
    request = urllib.request.Request(url, headers={"User-Agent": "engine-reapi/0.1"})
    with urllib.request.urlopen(request, context=context, timeout=60) as response:
        return response.read().decode("utf-8")


def fetch_pages():
    section = fetch(INDEX).split("## Video generation models", 1)[1].split("\n## ", 1)[0]
    pages = {}
    for line in section.splitlines():
        link = re.search(r"\((https://reapi\.ai/models/([^/)]+)/llms\.txt)\)", line)
        if link and "API not available" not in line:
            pages[link.group(2)] = fetch(link.group(1))
    if not pages:
        raise SystemExit(f"no video models found in {INDEX}; nothing changed")
    return pages


def parse_fields(text):
    fields = {}
    schema = text.split("## Input schema", 1)[1].split("\n## ", 1)[0]
    for line in schema.splitlines():
        match = re.match(r"- `([^`]+)` \(([^,]+), (required|optional)", line)
        if not match:
            continue
        name, kind, required = match.groups()
        field = fields[name] = {"type": kind, "required": required == "required"}
        rest = line[match.end():]
        if rest.startswith(', default "'):
            field["default"], end = json.JSONDecoder().raw_decode(rest[10:])
            rest = rest[10 + end:]
        elif rest.startswith(", default "):
            raw = re.match(r"[^,)]+", rest[10:]).group(0)
            try:
                field["default"] = json.loads(raw)
            except ValueError:  # a list or object, which is never a setting's start
                field["default"] = raw
            rest = rest[10 + len(raw):]
        bounds = re.match(r", range ([^–,)]*)–([^,)]*)", rest)
        if bounds:
            for key, value in zip(("min", "max"), bounds.groups()):
                if value not in ("", "…"):
                    field[key] = json.loads(value)
            rest = rest[bounds.end():]
        choices = re.match(r", one of: (.*?)\)(?: — .*)?$", rest)
        if choices:
            field["values"] = choices.group(1).split(" | ")
    return fields


def is_file(name, field):
    if re.search(r"-url|image-with-roles", field["type"]):
        return True
    return field["type"] in ("string", "string[]", "object[]") and bool(
        re.search(r"image|video|audio|frame", name))


def routing(model, fields):
    """Where the start picture, the end picture and each reference slot go."""
    if "content" in fields:
        return {"content": "content"}, list(SLOTS)
    files, slots = {}, []
    roles = fields.get("image_with_roles", {}).get("type") == "image-with-roles-list"
    for slot, names in SLOTS.items():
        if roles:  # the docs of these models use the plain lists, not reference_*_urls
            names = sorted(names, key=lambda n: n.startswith("reference_"))
        found = next((n for n in names if n in fields), None)
        if found:
            files[slot] = found
            slots.append(slot)
    start = next((n for n in ("first_frame_url", "first_frame_image", "first_frame", "image",
                              "image_url") if n in fields), None)
    end = next((n for n in ("last_frame_url", "last_frame_image", "last_frame") if n in fields), None)
    if roles or (not start and "image_with_roles" in fields):
        start = end = "image_with_roles"
    elif not start:
        start = next((n for n in ("image_urls", "reference_image_urls") if n in fields), None)
        if start and fields[start].get("max") == 2:
            end = start
    if start:
        files["start"] = start
    if end:
        files["end"] = end
    files.update(FILES.get(model, {}))
    return files, slots


def settings(slug, fields, files):
    """The page's choices, on/offs and numbers, each with its start value."""
    offered = {}
    for name, field in fields.items():
        choices = PROSE_CHOICES.get(slug, {}).get(name, field.get("values"))
        if field["type"] == "enum" or name in PROSE_CHOICES.get(slug, {}):
            kind = "select"
        elif field["type"] in ("boolean", "integer", "number") and not is_file(name, field):
            kind = field["type"]
        else:
            continue
        if kind == "integer" and "min" in field and field["min"] == field.get("max"):
            continue
        param = {"type": kind}
        if name != "seed" and "default" in field:
            param["default"] = str(field["default"]) if kind == "select" else field["default"]
        elif field["required"] and choices:
            param["default"] = choices[0]
        if kind == "select":
            param["options"] = choices
        else:
            param.update({key: field[key] for key in ("min", "max") if key in field})
        offered[name] = param
    # reAPI spells one setting several ways; one of each is enough.
    ratios = ["aspect_ratio", "size", "ratio"]
    if files.get("start") == "image_with_roles":
        ratios[:2] = ["size", "aspect_ratio"]
    ratios = sorted((n for n in ratios if n in offered),
                    key=lambda n: -len(offered[n].get("options", ())))
    lengths = [n for n in ("duration", "seconds", "duration_seconds") if n in offered]
    for name in ratios[1:] + lengths[1:]:
        del offered[name]
    return offered


def names(title, ids):
    """A display name per id: the page's title plus what tells the id apart."""
    words = {i: i.replace("doubao-", "").replace(".", "-").split("-") for i in ids}
    lists = list(words.values())
    head = tail = 0
    if len(ids) > 1:
        while all(len(w) > head and w[head] == lists[0][head] for w in lists):
            head += 1
        while all(len(w) - head > tail and w[-1 - tail] == lists[0][-1 - tail] for w in lists):
            tail += 1
    in_title = set(re.split(r"[ .\-]+", title.lower()))
    out = {}
    for model, parts in words.items():
        extra = parts[head:len(parts) - tail] if len(ids) > 1 else []
        extra = re.sub(r"(\d) (?=\d)", r"\1.", " ".join(w for w in extra if w not in in_title))
        out[model] = " ".join(
            [title] + ["PR" if w == "pr" else w[0].upper() + w[1:] for w in extra.split()])
    return out


def entries(slug, text):
    """Yield ``(id, name, prompt mode, wire ids, fields)`` for one page."""
    title = re.search(r"^# (.+?) API \(reAPI\)$", text, re.M).group(1)
    listed = re.search(r"^- Model ids: (.+)$", text, re.M) or re.search(
        r"^- Wire model id: (.+)$", text, re.M)
    ids = re.findall(r"`([^`]+)`", listed.group(1))
    fields = parse_fields(text)
    said = re.search(r"^- `prompt` \(string, (required|optional|conditional)([^,)]*)", text, re.M)
    if "content" in fields or (said and said.group(1) == "required" and not said.group(2)):
        prompt = "required"
    else:
        prompt = "optional" if said else "none"
    ways = {way: i for way in ("text", "image", "reference") for i in ids
            if i.endswith(f"-{way}-to-video")}
    if len(ways) == len(ids) == 3:
        yield ways["text"].removesuffix("-text-to-video"), title, prompt, ways, fields
        return
    for model, name in names(title, ids).items():
        yield model, name, prompt, {}, fields


def render(slug, model, name, prompt, wire_ids, fields):
    """The entry's TOML and standby YAML."""
    q = json.dumps
    files, slots = ({}, list(SLOTS)) if wire_ids else routing(model, fields)
    params = settings(slug, fields, files)
    label = f"{name} (reAPI)"
    toml = [f"id = {q(model)}", f"label = {q(label)}", 'category = "VID"', 'platform = "reapi"',
            f"endpoint = {q(model)}", 'mode = "async"', f"description = {q(name + ' through reAPI.')}",
            "", "[general]", 'kind = "video"', f"prompt = {q(prompt)}", f"slots = {q(slots)}",
            'duration_param_name = "duration"']
    for table, values in (("wire_ids", wire_ids), ("files", files)):
        if values:
            toml += ["", f"[general.{table}]"] + [f"{k} = {q(v)}" for k, v in values.items()]
    for slot in slots:
        toml += ["", f"[params.{slot}]", f"label = {q(slot.replace('_', ' ').capitalize())}",
                 'type = "text"', "list = true"]
    start = []
    for key, param in params.items():
        toml += ["", f"[params.{key}]", f"label = {q(key.replace('_', ' ').title())}"]
        for attr, value in param.items():
            if attr == "options":
                toml += ["options = ["] + [
                    f"  {{ value = {q(v)}, label = {q(v)} }}," for v in value] + ["]"]
            else:
                toml.append(f"{attr} = {q(value)}")
        if "default" in param:
            start.append(f"  {key}: {q(param['default'])}")
    profile = ["platform: reapi", "media_type: video", f"endpoint: {q(model)}",
               f"description: {q(label)}", "parameters:" if start else "parameters: {}", *start,
               'prompt_prefix: ""', 'prompt_suffix: ""', "duration_param_name: duration"]
    return "\n".join(toml) + "\n", "\n".join(profile) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pages", type=Path, help="folder of saved llms.txt pages (*.txt)")
    folder = parser.parse_args().pages
    if folder:
        pages = {p.stem: p.read_text(encoding="utf-8") for p in folder.glob("*.txt")}
        if not pages:
            raise SystemExit(f"no *.txt pages in {folder}; nothing changed")
    else:
        pages = fetch_pages()

    # Render everything before touching a file, so a page that cannot be read changes nothing.
    written = {}
    for slug, text in sorted(pages.items()):
        if slug not in KEEP_PAGES:
            for entry in entries(slug, text):
                written[entry[0]] = render(slug, *entry)
    for folder, suffix, part in ((TOMLS, ".toml", 0), (STANDBY, ".yaml", 1)):
        for old in folder.glob(f"*{suffix}"):
            if old.stem not in written and old.stem not in KEEP_FILES:
                old.unlink()
        for model, texts in written.items():
            (folder / f"{model}{suffix}").write_text(texts[part], encoding="utf-8", newline="\n")
    print(f"{len(written)} models written from {len(pages)} pages")


if __name__ == "__main__":
    main()
