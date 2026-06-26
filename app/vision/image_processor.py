"""
app/vision/image_processor.py
─────────────────────────────────────────────
Image loading, validation, resizing, and encoding utilities.
Used by FoodDetector and VisionService.
"""

from __future__ import annotations

import base64
import io
import logging
from pathlib import Path
from typing import Union

from app import config

logger = logging.getLogger(__name__)

ImageSource = Union[str, Path, bytes, "io.BytesIO"]


class ImageProcessor:
    """Static utility class for image preprocessing."""

    @staticmethod
    def load(source: ImageSource) -> "Image":  # type: ignore[name-defined]
        """Load a PIL Image from file path, bytes, or BytesIO."""
        from PIL import Image

        if isinstance(source, (str, Path)):
            return Image.open(source)
        elif isinstance(source, bytes):
            return Image.open(io.BytesIO(source))
        else:
            return Image.open(source)

    @staticmethod
    def normalize(img: "Image") -> "Image":  # type: ignore[name-defined]
        """Convert image to RGB (handles RGBA, palette, grayscale)."""
        if img.mode not in ("RGB",):
            return img.convert("RGB")
        return img

    @staticmethod
    def resize_if_needed(
        img: "Image",  # type: ignore[name-defined]
        max_dimension: int | None = None,
    ) -> "Image":  # type: ignore[name-defined]
        """Resize image so its longest edge ≤ max_dimension."""
        max_dim = max_dimension or config.IMAGE_MAX_DIMENSION
        w, h = img.size
        if max(w, h) <= max_dim:
            return img

        if w >= h:
            new_w, new_h = max_dim, int(h * max_dim / w)
        else:
            new_w, new_h = int(w * max_dim / h), max_dim

        from PIL import Image
        resized = img.resize((new_w, new_h), Image.LANCZOS)
        logger.debug("Resized: %dx%d → %dx%d", w, h, new_w, new_h)
        return resized

    @staticmethod
    def to_bytes(
        img: "Image",  # type: ignore[name-defined]
        fmt: str = "JPEG",
        quality: int = 85,
    ) -> bytes:
        """Encode PIL Image to bytes."""
        buf = io.BytesIO()
        img.save(buf, format=fmt, quality=quality, optimize=True)
        return buf.getvalue()

    @staticmethod
    def to_base64(
        source: ImageSource,
        max_dimension: int | None = None,
        mime_type: str = "image/jpeg",
    ) -> str:
        """
        Full pipeline: load → normalize → resize → base64 encode.
        Returns a data URI: "data:image/jpeg;base64,..."
        """
        img = ImageProcessor.load(source)
        img = ImageProcessor.normalize(img)
        img = ImageProcessor.resize_if_needed(img, max_dimension)
        raw_bytes = ImageProcessor.to_bytes(img)
        b64 = base64.b64encode(raw_bytes).decode("utf-8")
        return f"data:{mime_type};base64,{b64}"

    @staticmethod
    def validate(path: Union[str, Path]) -> tuple[bool, str]:
        """Validate file extension and size. Returns (is_valid, message)."""
        p = Path(path)
        if not p.exists():
            return False, f"File not found: {path}"

        suffix = p.suffix.lower().lstrip(".")
        if suffix not in config.SUPPORTED_IMAGE_TYPES:
            return False, f"Unsupported format '{suffix}'. Use: {config.SUPPORTED_IMAGE_TYPES}"

        size_mb = p.stat().st_size / (1024 * 1024)
        if size_mb > config.MAX_IMAGE_SIZE_MB:
            return False, f"File too large ({size_mb:.1f}MB > {config.MAX_IMAGE_SIZE_MB}MB)"

        return True, "OK"

    @staticmethod
    def get_dimensions(source: ImageSource) -> tuple[int, int]:
        """Return (width, height) without full decode."""
        from PIL import Image
        img = ImageProcessor.load(source)
        return img.size

    @staticmethod
    def save_streamlit_upload(uploaded_file, dest_dir: Path | None = None) -> Path:
        """Save a Streamlit UploadedFile to disk. Returns the saved path."""
        import uuid
        save_dir = dest_dir or config.UPLOAD_DIR
        save_dir.mkdir(parents=True, exist_ok=True)

        ext = Path(uploaded_file.name).suffix if hasattr(uploaded_file, "name") else ".jpg"
        fname = f"{uuid.uuid4().hex}{ext}"
        dest = save_dir / fname

        dest.write_bytes(uploaded_file.read() if hasattr(uploaded_file, "read") else uploaded_file)
        logger.info("Uploaded image saved: %s", dest)
        return dest
