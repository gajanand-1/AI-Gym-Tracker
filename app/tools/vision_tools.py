"""
app/tools/vision_tools.py
─────────────────────────────────────────────
Image preprocessing utilities for the vision pipeline.
Handles resizing, format validation, and base64 encoding.
"""

from __future__ import annotations

import base64
import io
import logging
from pathlib import Path

from app import config

logger = logging.getLogger(__name__)


def validate_image(file_path: str | Path) -> tuple[bool, str]:
    """
    Validate that a file is a supported image type and within size limits.
    Returns (is_valid, message).
    """
    path = Path(file_path)

    if not path.exists():
        return False, f"File not found: {file_path}"

    suffix = path.suffix.lower().lstrip(".")
    if suffix not in config.SUPPORTED_IMAGE_TYPES:
        return False, f"Unsupported image type '{suffix}'. Supported: {config.SUPPORTED_IMAGE_TYPES}"

    size_mb = path.stat().st_size / (1024 * 1024)
    if size_mb > config.MAX_IMAGE_SIZE_MB:
        return False, f"Image too large ({size_mb:.1f}MB). Maximum: {config.MAX_IMAGE_SIZE_MB}MB"

    return True, "OK"


def preprocess_image(
    source: str | Path | bytes,
    max_dimension: int | None = None,
    output_format: str = "JPEG",
    quality: int = 85,
) -> bytes:
    """
    Load, resize (if needed), and return image bytes ready for encoding.

    source: file path, bytes, or BytesIO
    max_dimension: resize so the longest edge ≤ max_dimension pixels
    """
    from PIL import Image  # lazy import — only needed for vision

    max_dim = max_dimension or config.IMAGE_MAX_DIMENSION

    # Load image
    if isinstance(source, (str, Path)):
        img = Image.open(source)
    else:
        img = Image.open(io.BytesIO(source) if isinstance(source, bytes) else source)

    # Convert to RGB (handles PNG with transparency, RGBA, palette modes)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")

    # Resize if needed
    w, h = img.size
    if max(w, h) > max_dim:
        if w >= h:
            new_w = max_dim
            new_h = int(h * max_dim / w)
        else:
            new_h = max_dim
            new_w = int(w * max_dim / h)
        img = img.resize((new_w, new_h), Image.LANCZOS)
        logger.debug("Image resized: %dx%d → %dx%d", w, h, new_w, new_h)

    # Encode to bytes
    buf = io.BytesIO()
    img.save(buf, format=output_format, quality=quality, optimize=True)
    return buf.getvalue()


def image_to_base64(
    source: str | Path | bytes,
    mime_type: str = "image/jpeg",
) -> str:
    """
    Preprocess and base64-encode an image for the Groq API.
    Returns a data URI string: "data:image/jpeg;base64,/9j/..."
    """
    img_bytes = preprocess_image(source)
    b64 = base64.b64encode(img_bytes).decode("utf-8")
    return f"data:{mime_type};base64,{b64}"


def save_uploaded_image(uploaded_file: object, filename: str | None = None) -> Path:
    """
    Save a Streamlit UploadedFile to the uploads directory.
    Returns the saved file path.
    """
    import uuid
    upload_dir = config.UPLOAD_DIR
    upload_dir.mkdir(parents=True, exist_ok=True)

    ext = "jpg"
    if hasattr(uploaded_file, "name"):
        ext = Path(uploaded_file.name).suffix.lstrip(".") or "jpg"

    fname = filename or f"{uuid.uuid4().hex}.{ext}"
    dest = upload_dir / fname

    if hasattr(uploaded_file, "read"):
        dest.write_bytes(uploaded_file.read())
    elif isinstance(uploaded_file, (bytes, bytearray)):
        dest.write_bytes(uploaded_file)

    logger.info("Image saved: %s", dest)
    return dest


def get_image_mime_type(path: str | Path) -> str:
    """Return MIME type for a given image path."""
    ext = Path(path).suffix.lower().lstrip(".")
    mime_map = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
        "gif": "image/gif",
    }
    return mime_map.get(ext, "image/jpeg")
