"""Validate and normalize listing photos before storing them locally."""
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError
from flask import current_app

from .util import BusinessError


MAX_IMAGES = 4
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 16_000_000


def upload_directory():
    return Path(current_app.static_folder) / "uploads"


def prepare_images(files):
    selected = [file for file in files if file and file.filename]
    if len(selected) > MAX_IMAGES:
        raise BusinessError("Upload at most four photos.")
    prepared = []
    for file in selected:
        raw = file.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:
            raise BusinessError("Each photo must be 5 MB or smaller.")
        try:
            with Image.open(BytesIO(raw)) as original:
                if original.format not in {"JPEG", "PNG", "WEBP"}:
                    raise BusinessError("Use JPEG, PNG or WebP photos.")
                if original.width * original.height > MAX_PIXELS:
                    raise BusinessError("Photo dimensions are too large.")
                original.load()
                image = ImageOps.exif_transpose(original)
                image.thumbnail((1600, 1600))
                if image.mode in {"RGBA", "LA"} or (image.mode == "P" and "transparency" in image.info):
                    background = Image.new("RGB", image.size, "white")
                    background.paste(image.convert("RGBA"), mask=image.convert("RGBA").getchannel("A"))
                    image = background
                else:
                    image = image.convert("RGB")
                result = BytesIO()
                image.save(result, format="JPEG", quality=85, optimize=True)
                prepared.append(result.getvalue())
        except BusinessError:
            raise
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            raise BusinessError("The selected file is not a valid photo.")
    return prepared


def store_images(cursor, product_id, encoded_images, occupied_positions, written_paths):
    available = [position for position in range(1, MAX_IMAGES + 1) if position not in occupied_positions]
    if len(encoded_images) > len(available):
        raise BusinessError("This item can have at most four photos.")
    folder = upload_directory()
    folder.mkdir(parents=True, exist_ok=True)
    for position, content in zip(available, encoded_images):
        filename = uuid4().hex + ".jpg"
        path = folder / filename
        path.write_bytes(content)
        written_paths.append(path)
        cursor.execute("INSERT INTO product_images (product_id,filename,position) VALUES (%s,%s,%s)",
                       (product_id, filename, position))


def cleanup_paths(paths):
    for path in paths:
        path.unlink(missing_ok=True)
