import os
import re
from email import policy
from email.parser import BytesParser
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4


MAX_BYTES = 5 * 1024 * 1024
FORM_OVERHEAD = 64 * 1024
FORMATS = {
    ".png": ("image/png", (b"\x89PNG\r\n\x1a\n",)),
    ".jpeg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".jpg": ("image/jpeg", (b"\xff\xd8\xff",)),
    ".gif": ("image/gif", (b"GIF87a", b"GIF89a")),
    ".bmp": ("image/bmp", (b"BM",)),
}


class ImageError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def store_image(directory, content_type, body, field, max_bytes, extensions):
    if len(body) > max_bytes + FORM_OVERHEAD:
        raise ImageError(413, "Image exceeds the configured size limit.")
    if not content_type or "\n" in content_type or "\r" in content_type:
        raise ImageError(400, "Expected multipart/form-data.")
    headers = f"Content-Type: {content_type}\r\n\r\n".encode()
    form = BytesParser(policy=policy.default).parsebytes(headers + body)
    if form.get_content_type() != "multipart/form-data" or form.defects:
        raise ImageError(400, "Expected a valid multipart/form-data upload.")
    files = [part for part in form.iter_parts()
             if part.get_param("name", header="content-disposition") == field]
    if len(files) != 1 or not files[0].get_filename():
        raise ImageError(400, f"Expected one file in the {field} field.")
    part = files[0]
    ext = Path(part.get_filename()).suffix.lower()
    data = part.get_payload(decode=True)
    if not data or ext not in extensions or ext not in FORMATS or not data.startswith(FORMATS[ext][1]):
        raise ImageError(415, "Unsupported image format.")
    if len(data) > max_bytes:
        raise ImageError(413, "Image exceeds the configured size limit.")

    filename = f"image_{uuid4().hex}{ext}"
    tmp = NamedTemporaryFile(dir=directory, delete=False)
    try:
        with tmp:
            tmp.write(data)
        os.replace(tmp.name, directory / filename)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return {"message": "successfully uploaded file", "filename": filename, "mimetype": FORMATS[ext][0]}


def fetch_image(directory, filename):
    if not re.fullmatch(r"image_[a-zA-Z0-9_-]+\.(?:png|jpe?g|gif|bmp)", filename):
        raise ImageError(400, "Invalid image filename.")
    path = directory / filename
    if path.is_symlink() or not path.is_file():
        raise ImageError(404, "Image not found.")
    return path, FORMATS[path.suffix][0]
