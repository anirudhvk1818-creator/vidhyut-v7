"""AI image generation with Gemini image models."""
import re
import time
from pathlib import Path

from google.genai import types

from core import config
from core.events import bus
from core.tooling import safe_once


@safe_once
def generate_image(prompt: str, filename: str = "") -> str:
    """Create an AI image from a text description (photo, anime, logo, poster, wallpaper, thumbnail … any style).
    Saves it in Pictures/VIDHYUT and shows it in the chat. Write the prompt in English, rich in detail."""
    from core.gemini_engine import engine
    out_dir = Path.home() / "Pictures" / "VIDHYUT"
    out_dir.mkdir(parents=True, exist_ok=True)
    errs = []
    for model in engine.image_models():
        bus.status.emit(f"🎨 Generating image with {model} …")
        try:
            r = engine.client().models.generate_content(
                model=model, contents=prompt,
                config=types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"]))
        except Exception as e:  # noqa
            errs.append(f"{model}: {str(e)[:140]}")
            continue
        for cand in (r.candidates or []):
            parts = cand.content.parts if cand.content and cand.content.parts else []
            for part in parts:
                inline = getattr(part, "inline_data", None)
                if inline and inline.data:
                    ext = "jpg" if "jpeg" in (inline.mime_type or "") else "png"
                    base = re.sub(r"[^\w\-]+", "_", (filename or prompt)[:40]).strip("_") or "image"
                    path = out_dir / f"{base}_{time.strftime('%H%M%S')}.{ext}"
                    path.write_bytes(inline.data)
                    config.set_many(image_model=model)
                    bus.image.emit(str(path))
                    return f"Image created and shown in the chat. Saved at {path}"
        errs.append(f"{model}: no image in the reply")
    return ("ERROR: image generation failed. " + " | ".join(errs[-3:]) +
            " (Free API keys often have no image quota; enable billing in Google AI Studio or try later.)")
