"""PNG and JPEG uploads (logos and page screenshots)."""

from fastapi import HTTPException, Response, UploadFile, status

from showpath_api.knowledge.storage import Storage

MAX_BYTES = 5 * 1024 * 1024
PNG = b"\x89PNG\r\n\x1a\n"
# Decided by the first bytes of the file, never by its name. No SVG: it can contain scripts.
_KINDS = ((PNG, ".png", "image/png"), (b"\xff\xd8\xff", ".jpg", "image/jpeg"))


async def read_image(file: UploadFile) -> tuple[bytes, str, str]:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "The image is bigger than 5 MB")
    for magic, ext, content_type in _KINDS:
        if data.startswith(magic):
            return data, ext, content_type
    raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a PNG or JPEG image")


async def image_response(storage: Storage, key: str | None) -> Response:
    if not key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No image")
    try:
        data = await storage.get(key)
    except Exception:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No image") from None
    content_type = "image/png" if data.startswith(PNG) else "image/jpeg"
    return Response(data, media_type=content_type, headers={"X-Content-Type-Options": "nosniff"})
