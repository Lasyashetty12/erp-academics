"""Cloudflare R2 / Django Storage helper for media uploads."""
from __future__ import annotations

import os
import posixpath
import uuid
from typing import BinaryIO

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from PIL import Image


def save_uploaded_media(category: str, filename: str, content: bytes | BinaryIO) -> str:
    """Persist an uploaded file to Cloudflare R2 (or local storage in dev) and return its URL."""
    ext = posixpath.splitext(filename or "file.bin")[1].lower()[:16] or ".bin"
    key = f"{category.strip('/')}/{uuid.uuid4().hex}{ext}"
    if isinstance(content, (bytes, bytearray)):
        saved_path = default_storage.save(key, ContentFile(bytes(content)))
    else:
        saved_path = default_storage.save(key, content)

    public_base = os.environ.get("R2_PUBLIC_BASE_URL", "").strip().rstrip("/")
    if getattr(settings, "R2_ENABLED", False) and public_base:
        return f"{public_base}/{saved_path.lstrip('/')}"
    return default_storage.url(saved_path)


PHOTO_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
PHOTO_MAX_BYTES = 5 * 1024 * 1024


class PhotoError(ValueError):
    """The uploaded file cannot be used as a photo; the message is shown to the user."""


def save_uploaded_photo(category: str, file) -> str:
    """Check that an upload really is a JPG, PNG or WEBP of a sensible size, save it and return its URL."""
    if file.size > PHOTO_MAX_BYTES:
        raise PhotoError("The photo must be smaller than 5 MB.")
    try:
        with Image.open(file) as image:
            extension = PHOTO_EXTENSIONS.get(image.format)
            image.verify()
    except Exception:  # Pillow raises many different errors for files that are not images
        extension = None
    if not extension:
        raise PhotoError("Use a JPG, PNG or WEBP photo.")
    file.seek(0)
    return save_uploaded_media(category, f"photo{extension}", file)
