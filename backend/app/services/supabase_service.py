"""Supabase SDK integration: lazy zero-lag client, private encrypted bundle Storage, and health probe."""

import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings

settings = get_settings()
_bucket_verified = False


def is_supabase_sdk_configured() -> bool:
    """Return True if SUPABASE_URL and a Supabase API key are provided."""
    return bool(
        settings.SUPABASE_URL.strip()
        and (settings.SUPABASE_SERVICE_ROLE_KEY.strip() or settings.SUPABASE_ANON_KEY.strip())
    )


@lru_cache(maxsize=1)
def get_supabase_client():
    """Return cached Supabase client (lazy-loaded only when configured)."""
    if not is_supabase_sdk_configured():
        return None
    from supabase import create_client

    key = settings.SUPABASE_SERVICE_ROLE_KEY.strip() or settings.SUPABASE_ANON_KEY.strip()
    return create_client(settings.SUPABASE_URL.strip(), key)


def ensure_storage_bucket() -> bool:
    """Create the private encrypted bundle bucket once per process if missing."""
    global _bucket_verified
    if _bucket_verified:
        return True
    client = get_supabase_client()
    if client is None:
        return False
    try:
        buckets = client.storage.list_buckets()
        names = {getattr(b, "name", None) or (b.get("name") if isinstance(b, dict) else None) for b in buckets}
        if settings.SUPABASE_STORAGE_BUCKET not in names:
            client.storage.create_bucket(
                settings.SUPABASE_STORAGE_BUCKET,
                options={"public": False},
            )
        _bucket_verified = True
        return True
    except Exception:
        return False


def upload_bundle_to_supabase(paper_id: str, centre_id: int, encrypted_blob: bytes) -> bool:
    """Upload a single AES-256-GCM encrypted centre bundle to private Supabase Storage."""
    if not (settings.SUPABASE_USE_STORAGE and is_supabase_sdk_configured()):
        return False
    client = get_supabase_client()
    if client is None or not ensure_storage_bucket():
        return False
    path = f"{paper_id}/centre_{centre_id:03d}.bin"
    client.storage.from_(settings.SUPABASE_STORAGE_BUCKET).upload(
        path=path,
        file=encrypted_blob,
        file_options={"content-type": "application/octet-stream", "upsert": "true"},
    )
    return True


def sync_bundles_background(paper_id: str, bundle_items: list[tuple[int, bytes]]) -> None:
    """Upload 500 encrypted bundles concurrently in the background with zero API lag."""
    if not (settings.SUPABASE_USE_STORAGE and is_supabase_sdk_configured()):
        return
    if not ensure_storage_bucket():
        return
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda item: upload_bundle_to_supabase(paper_id, item[0], item[1]), bundle_items))


def download_bundle_from_supabase(paper_id: str, centre_id: int) -> bytes | None:
    """Fetch an encrypted bundle from private Supabase Storage if enabled."""
    if not (settings.SUPABASE_USE_STORAGE and is_supabase_sdk_configured()):
        return None
    client = get_supabase_client()
    if client is None:
        return None
    try:
        path = f"{paper_id}/centre_{centre_id:03d}.bin"
        return client.storage.from_(settings.SUPABASE_STORAGE_BUCKET).download(path)
    except Exception:
        return None


def check_supabase_status(db: Session) -> dict:
    """Measure live DB latency and report Supabase Postgres + SDK + Storage status."""
    t0 = time.perf_counter()
    db.execute(text("SELECT 1"))
    db_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    eff_url = settings.effective_database_url
    if "supabase" in eff_url:
        db_backend = "supabase_postgresql"
    elif eff_url.startswith("postgresql"):
        db_backend = "postgresql"
    else:
        db_backend = "sqlite_local"

    sdk_ok = is_supabase_sdk_configured()
    bucket_ok = False
    if db_backend == "supabase_postgresql":
        try:
            row = db.execute(
                text("SELECT 1 FROM storage.buckets WHERE id = :b"),
                {"b": settings.SUPABASE_STORAGE_BUCKET},
            ).first()
            bucket_ok = row is not None
        except Exception:
            bucket_ok = False
    elif sdk_ok and settings.SUPABASE_USE_STORAGE:
        bucket_ok = ensure_storage_bucket()
    mode = "connected" if (db_backend == "supabase_postgresql" or sdk_ok) else "standby_local_db"

    return {
        "mode": mode,
        "db_backend": db_backend,
        "db_latency_ms": db_latency_ms,
        "supabase_sdk_configured": sdk_ok,
        "storage_enabled": settings.SUPABASE_USE_STORAGE,
        "storage_bucket": settings.SUPABASE_STORAGE_BUCKET,
        "storage_bucket_ready": bucket_ok,
    }
