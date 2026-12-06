"""Gemini modular image generator with locked style reference anchors and KeyRing rotation.

Uses `gemini-3.1-flash-image` (with automatic KeyRing rotation across GEMINI_API_KEYS) to
generate papercraft diorama layers, modular #FFFFFF prop kits, and character Master Turnarounds
strictly anchored to `assets/style_refs/ref_graveyard_couple.jpg`.
"""

from __future__ import annotations

import os
import pathlib
import re
import time
from typing import Any

from PIL import Image

from .common import KeyRing, PipelineError, atomic_out, gemini_api_keys

DEFAULT_IMAGE_MODEL = "gemini-3.1-flash-image"


def _make_client(api_key: str):
    from google import genai
    from google.genai import types
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version="v1beta", retry_options=types.HttpRetryOptions(attempts=1)),
    )


def generate_modular_image(
    prompt: str,
    out_path: pathlib.Path,
    anchor_paths: list[pathlib.Path] | None = None,
    aspect_ratio: str = "16:9",
    model: str = DEFAULT_IMAGE_MODEL,
) -> dict[str, Any]:
    """Generate one reference-anchored image via Gemini Image API and save atomically."""
    from google.genai import types

    contents: list[Any] = []
    for ap in anchor_paths or []:
        if not ap.exists():
            raise PipelineError(f"Gambar anchor tidak ditemukan: {ap}")
        contents.append(Image.open(ap).convert("RGB"))
    contents.append(prompt)

    ring = KeyRing(gemini_api_keys())
    last_err = ""
    while True:
        client = _make_client(ring.key)
        for attempt in range(3):
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        response_modalities=["IMAGE"],
                        image_config=types.ImageConfig(aspect_ratio=aspect_ratio),
                    ),
                )
                img_bytes: bytes | None = None
                for cand in getattr(resp, "candidates", None) or []:
                    content = getattr(cand, "content", None)
                    for part in getattr(content, "parts", None) or []:
                        inline = getattr(part, "inline_data", None)
                        if inline and getattr(inline, "data", None):
                            img_bytes = bytes(inline.data)
                            break
                    if img_bytes:
                        break
                if not img_bytes:
                    raise PipelineError("Respon Gemini Image tidak berisi data gambar.")

                tmp = atomic_out(out_path)
                tmp.write_bytes(img_bytes)
                # Normalize cleanly via PIL to ensure valid format matching extension.
                with Image.open(tmp) as im:
                    w, h = im.size
                    if out_path.suffix.lower() in {".jpg", ".jpeg"}:
                        im.convert("RGB").save(tmp, format="JPEG", quality=94)
                    else:
                        im.save(tmp, format="PNG")
                os.replace(tmp, out_path)
                return {"out": str(out_path), "size": [w, h], "model": model, "key_used": ring.label}
            except Exception as exc:
                msg = ring.scrub(str(exc))
                last_err = msg
                is_quota_or_auth = bool(re.search(r"\b(400|401|403|429)\b|quota|RESOURCE_EXHAUSTED", msg, re.IGNORECASE))
                if is_quota_or_auth:
                    break  # immediately rotate to next key
                if attempt < 2:
                    time.sleep(3.0 * (attempt + 1))
                    continue
                raise PipelineError(f"Gemini Image gagal: {msg[:500]}") from None

        if not ring.next():
            raise PipelineError(f"Semua key ({len(ring.keys)}) gagal/habis kuota untuk {model}: {last_err[:400]}")
