"""FTP hosting for public image URLs.

Uploads images to the FTP server so they're accessible via public URL,
which is required by Instagram's Graph API for publishing.
"""
from __future__ import annotations

import ftplib
import hashlib
from pathlib import Path

from rusvel.config import FTP_HOST, FTP_USER, FTP_PASS, FTP_PUBLIC_URL

REMOTE_DIR = "media"


def _check_config() -> None:
    if not all([FTP_HOST, FTP_USER, FTP_PASS, FTP_PUBLIC_URL]):
        raise RuntimeError("FTP hosting not configured. Set FTP_HOST, FTP_USER, FTP_PASS, FTP_PUBLIC_URL in .env")


def _connect() -> ftplib.FTP:
    ftp = ftplib.FTP(FTP_HOST)
    ftp.login(FTP_USER, FTP_PASS)
    return ftp


def _ensure_remote_dir(ftp: ftplib.FTP, dirname: str) -> None:
    try:
        ftp.mkd(dirname)
    except ftplib.error_perm:
        pass  # Already exists


def upload_image(local_path: str, remote_name: str | None = None) -> str:
    """Upload a local image to the FTP server.

    Args:
        local_path: Path to the local image file
        remote_name: Optional custom filename. If not provided, uses a hash-based name.

    Returns:
        Public URL of the uploaded image
    """
    _check_config()
    path = Path(local_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {local_path}")

    if not remote_name:
        file_hash = hashlib.md5(path.read_bytes()).hexdigest()[:12]
        remote_name = f"{file_hash}{path.suffix.lower()}"

    ftp = _connect()
    try:
        _ensure_remote_dir(ftp, REMOTE_DIR)
        with open(path, "rb") as f:
            ftp.storbinary(f"STOR {REMOTE_DIR}/{remote_name}", f)
    finally:
        ftp.quit()

    return f"{FTP_PUBLIC_URL.rstrip('/')}/{REMOTE_DIR}/{remote_name}"


def upload_all_media_assets() -> list[dict]:
    """Upload all local media assets that don't have a public URL yet.

    Returns:
        List of results with asset_id, filename, url or error
    """
    _check_config()
    from rusvel.db.database import init_db, get_session, MediaAssetDB

    init_db()
    session = get_session()
    results = []

    try:
        assets = session.query(MediaAssetDB).filter(
            MediaAssetDB.local_path.isnot(None),
            MediaAssetDB.public_url.is_(None),
        ).all()

        if not assets:
            return []

        ftp = _connect()
        _ensure_remote_dir(ftp, REMOTE_DIR)

        for asset in assets:
            path = Path(asset.local_path)
            if not path.exists():
                results.append({"id": asset.id, "filename": asset.filename, "status": "error", "error": "File not found"})
                continue

            try:
                file_hash = hashlib.md5(path.read_bytes()).hexdigest()[:12]
                remote_name = f"{file_hash}{path.suffix.lower()}"
                with open(path, "rb") as f:
                    ftp.storbinary(f"STOR {REMOTE_DIR}/{remote_name}", f)
                url = f"{FTP_PUBLIC_URL.rstrip('/')}/{REMOTE_DIR}/{remote_name}"
                asset.public_url = url
                session.commit()
                results.append({"id": asset.id, "filename": asset.filename, "status": "uploaded", "url": url})
            except Exception as e:
                results.append({"id": asset.id, "filename": asset.filename, "status": "error", "error": str(e)})

        ftp.quit()
    finally:
        session.close()

    return results
