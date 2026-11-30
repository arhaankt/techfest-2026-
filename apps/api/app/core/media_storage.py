"""Optional Supabase Storage REST object sync for persistent uploads across ephemeral containers."""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


def _clean_object_path(object_path: str) -> str:
    return "/".join(part for part in object_path.replace("\\", "/").split("/") if part and part != "..")


def backup_file_to_cloud(
    settings: Settings,
    *,
    object_path: str,
    local_file_path: Path,
    content_type: str | None = None,
) -> bool:
    """Upload a locally written media file to Supabase Storage when configured. Returns True on upload."""
    if not settings.supabase_storage_configured or not local_file_path.is_file():
        return False

    clean_path = _clean_object_path(object_path)
    base_url = settings.supabase_url.strip().rstrip("/")
    bucket = settings.supabase_storage_bucket.strip()
    key = settings.supabase_service_role_key.strip()
    mime = content_type or mimetypes.guess_type(local_file_path.name)[0] or "application/octet-stream"
    url = f"{base_url}/storage/v1/object/{bucket}/{clean_path}"

    try:
        raw_bytes = local_file_path.read_bytes()
        headers = {
            "Authorization": f"Bearer {key}",
            "apikey": key,
            "Content-Type": mime,
            "x-upsert": "true",
        }
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(url, content=raw_bytes, headers=headers)
            if resp.status_code in (400, 404):
                # Ensure bucket exists automatically if operator skipped manual bucket creation
                client.post(
                    f"{base_url}/storage/v1/bucket",
                    json={"id": bucket, "name": bucket, "public": False},
                    headers={
                        "Authorization": f"Bearer {key}",
                        "apikey": key,
                        "Content-Type": "application/json",
                    },
                )
                resp = client.post(url, content=raw_bytes, headers=headers)
        if 200 <= resp.status_code < 300:
            return True
        logger.warning(
            "Supabase Storage upload returned HTTP %s for object '%s'",
            resp.status_code,
            clean_path,
        )
    except Exception as exc:
        logger.warning(
            "Supabase Storage upload error (%s) for object '%s'",
            type(exc).__name__,
            clean_path,
        )
    return False


def restore_file_from_cloud(
    settings: Settings,
    *,
    object_path: str,
    local_file_path: Path,
) -> bool:
    """Restore a missing media file from Supabase Storage into the local cache directory."""
    if local_file_path.is_file():
        return True
    if not settings.supabase_storage_configured:
        return False

    clean_path = _clean_object_path(object_path)
    base_url = settings.supabase_url.strip().rstrip("/")
    bucket = settings.supabase_storage_bucket.strip()
    key = settings.supabase_service_role_key.strip()
    url = f"{base_url}/storage/v1/object/{bucket}/{clean_path}"

    try:
        with httpx.Client(timeout=25.0) as client:
            resp = client.get(
                url,
                headers={
                    "Authorization": f"Bearer {key}",
                    "apikey": key,
                },
            )
        if resp.status_code == 200 and resp.content:
            local_file_path.parent.mkdir(parents=True, exist_ok=True)
            local_file_path.write_bytes(resp.content)
            return True
    except Exception as exc:
        logger.warning(
            "Supabase Storage fetch error (%s) for object '%s'",
            type(exc).__name__,
            clean_path,
        )
    return False
