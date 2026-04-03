"""Canva Connect API integration for Rusvel.

Handles OAuth2 PKCE authentication, asset uploads, and design creation.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from rusvel.config import (
    CANVA_CLIENT_ID,
    CANVA_CLIENT_SECRET,
    CANVA_REDIRECT_URI,
    CANVA_TOKEN_FILE,
    DATA_DIR,
)

CANVA_API_BASE = "https://api.canva.com/rest/v1"
CANVA_AUTH_URL = "https://www.canva.com/api/oauth/authorize"
CANVA_TOKEN_URL = f"{CANVA_API_BASE}/oauth/token"

CANVA_SCOPES = "design:content:write design:meta:read asset:write asset:read profile:read brandtemplate:meta:read brandtemplate:content:read folder:write"

# Instagram post: 1080x1080, Story/Reel: 1080x1920, TikTok: 1080x1920
DESIGN_PRESETS = {
    "instagram_feed": {"width": 1080, "height": 1080},
    "instagram_story": {"width": 1080, "height": 1920},
    "instagram_reel": {"width": 1080, "height": 1920},
    "instagram_carousel": {"width": 1080, "height": 1080},
    "tiktok": {"width": 1080, "height": 1920},
}


# --- OAuth2 PKCE Flow ---

def _generate_pkce() -> tuple[str, str]:
    """Generate PKCE code_verifier and code_challenge."""
    code_verifier = secrets.token_urlsafe(96)[:128]
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    code_challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return code_verifier, code_challenge


def _save_token(token_data: dict) -> None:
    """Save token to disk."""
    DATA_DIR.mkdir(exist_ok=True)
    token_data["saved_at"] = time.time()
    CANVA_TOKEN_FILE.write_text(json.dumps(token_data, indent=2))


def _load_token() -> dict | None:
    """Load token from disk."""
    if not CANVA_TOKEN_FILE.exists():
        return None
    try:
        return json.loads(CANVA_TOKEN_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return None


def _is_token_valid(token_data: dict) -> bool:
    """Check if token is still valid (with 5 min buffer)."""
    saved_at = token_data.get("saved_at", 0)
    expires_in = token_data.get("expires_in", 0)
    return time.time() < (saved_at + expires_in - 300)


def _refresh_token(token_data: dict) -> dict:
    """Refresh an expired access token."""
    auth_str = base64.b64encode(
        f"{CANVA_CLIENT_ID}:{CANVA_CLIENT_SECRET}".encode()
    ).decode()

    resp = httpx.post(
        CANVA_TOKEN_URL,
        headers={
            "Authorization": f"Basic {auth_str}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={
            "grant_type": "refresh_token",
            "refresh_token": token_data["refresh_token"],
        },
    )
    resp.raise_for_status()
    new_token = resp.json()
    _save_token(new_token)
    return new_token


def get_access_token() -> str:
    """Get a valid access token, refreshing if necessary."""
    token_data = _load_token()
    if token_data is None:
        raise RuntimeError(
            "No Canva token found. Run 'rusvel canva-auth' first to authenticate."
        )

    if not _is_token_valid(token_data):
        token_data = _refresh_token(token_data)

    return token_data["access_token"]


def authenticate() -> dict:
    """Run the OAuth2 PKCE flow. Opens browser for user authorization.

    Returns the token data dict.
    """
    code_verifier, code_challenge = _generate_pkce()
    state = secrets.token_urlsafe(32)

    params = {
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "scope": CANVA_SCOPES,
        "response_type": "code",
        "client_id": CANVA_CLIENT_ID,
        "redirect_uri": CANVA_REDIRECT_URI,
        "state": state,
    }

    auth_url = f"{CANVA_AUTH_URL}?{urlencode(params)}"

    # Callback server to capture the authorization code
    auth_code = {}

    class CallbackHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query)

            if qs.get("state", [None])[0] != state:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"Invalid state parameter")
                return

            if "code" in qs:
                auth_code["code"] = qs["code"][0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(
                    b"<html><body><h2>Autenticacion exitosa!</h2>"
                    b"<p>Podes cerrar esta ventana y volver a la terminal.</p>"
                    b"</body></html>"
                )
            else:
                error = qs.get("error", ["unknown"])[0]
                auth_code["error"] = error
                self.send_response(400)
                self.end_headers()
                self.wfile.write(f"Error: {error}".encode())

        def log_message(self, format, *args):
            pass  # Suppress server logs

    # Parse port from redirect URI
    parsed_uri = urlparse(CANVA_REDIRECT_URI)
    port = parsed_uri.port or 8001

    server = HTTPServer(("localhost", port), CallbackHandler)
    server_thread = threading.Thread(target=server.handle_request)
    server_thread.start()

    print(f"\nAbriendo navegador para autenticacion de Canva...")
    print(f"Si no se abre automaticamente, visita:\n{auth_url}\n")
    webbrowser.open(auth_url)

    server_thread.join(timeout=120)
    server.server_close()

    if "error" in auth_code:
        raise RuntimeError(f"Canva auth failed: {auth_code['error']}")
    if "code" not in auth_code:
        raise RuntimeError("No authorization code received (timeout).")

    # Exchange code for token
    auth_str = base64.b64encode(
        f"{CANVA_CLIENT_ID}:{CANVA_CLIENT_SECRET}".encode()
    ).decode()

    resp = httpx.post(
        CANVA_TOKEN_URL,
        headers={
            "Authorization": f"Basic {auth_str}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        data={
            "grant_type": "authorization_code",
            "code": auth_code["code"],
            "code_verifier": code_verifier,
            "redirect_uri": CANVA_REDIRECT_URI,
        },
    )
    resp.raise_for_status()
    token_data = resp.json()
    _save_token(token_data)
    return token_data


# --- API Client ---

def _headers() -> dict:
    """Get authorization headers."""
    token = get_access_token()
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def get_profile() -> dict:
    """Get the authenticated user's profile."""
    resp = httpx.get(f"{CANVA_API_BASE}/users/me", headers=_headers())
    resp.raise_for_status()
    return resp.json()


# --- Asset Management ---

def upload_asset(file_path: str, name: str | None = None) -> dict:
    """Upload an image/video asset to Canva.

    Args:
        file_path: Path to the file to upload
        name: Display name for the asset (max 50 chars)

    Returns:
        Asset data dict with id, name, etc.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    asset_name = name or path.stem[:50]
    name_b64 = base64.b64encode(asset_name.encode("utf-8")).decode("ascii")

    token = get_access_token()
    with open(path, "rb") as f:
        file_bytes = f.read()

    resp = httpx.post(
        f"{CANVA_API_BASE}/asset-uploads",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/octet-stream",
            "Asset-Upload-Metadata": json.dumps({"name_base64": name_b64}),
        },
        content=file_bytes,
        timeout=60,
    )
    resp.raise_for_status()
    result = resp.json()

    # Poll for completion if in_progress
    job = result.get("job", {})
    job_id = job.get("id")
    while job.get("status") == "in_progress" and job_id:
        time.sleep(2)
        poll_resp = httpx.get(
            f"{CANVA_API_BASE}/asset-uploads/{job_id}",
            headers=_headers(),
        )
        poll_resp.raise_for_status()
        result = poll_resp.json()
        job = result.get("job", {})

    if job.get("status") == "failed":
        raise RuntimeError(f"Asset upload failed: {job.get('error', {})}")

    return job.get("asset", result)


def upload_asset_from_url(url: str, name: str) -> dict:
    """Upload an asset to Canva from a URL.

    Args:
        url: Public URL of the image/video
        name: Display name for the asset

    Returns:
        Asset data dict
    """
    resp = httpx.post(
        f"{CANVA_API_BASE}/asset-uploads",
        headers=_headers(),
        json={"url": url, "name": name},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# --- Design Creation ---

def create_design(
    design_type: str = "instagram_feed",
    title: str = "Rusvel Post",
    asset_id: str | None = None,
) -> dict:
    """Create a new Canva design.

    Args:
        design_type: One of: instagram_feed, instagram_story, instagram_reel,
                     instagram_carousel, tiktok
        title: Name of the design
        asset_id: Optional asset ID to insert into the design

    Returns:
        Design data with edit_url and view_url
    """
    dims = DESIGN_PRESETS.get(design_type)
    if not dims:
        raise ValueError(f"Unknown design type: {design_type}. Use: {list(DESIGN_PRESETS.keys())}")

    body = {
        "design_type": {
            "type": "custom",
            "width": dims["width"],
            "height": dims["height"],
        },
        "title": title[:255],
    }

    if asset_id:
        body["asset_id"] = asset_id

    resp = httpx.post(
        f"{CANVA_API_BASE}/designs",
        headers=_headers(),
        json=body,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def create_design_for_post(post_id: int) -> dict:
    """Create a Canva design tailored to a specific content post.

    Reads the post from the database and creates a design with the
    appropriate dimensions for the platform and post type.
    """
    from rusvel.db.repositories import ContentRepository

    repo = ContentRepository()
    try:
        post = repo.get_by_id(post_id)
        if not post:
            raise ValueError(f"Post #{post_id} not found")

        # Map platform + post_type to design type
        platform = post.platform.value
        post_type = post.post_type.value

        if platform == "tiktok":
            design_type = "tiktok"
        elif post_type in ("reel", "story"):
            design_type = f"instagram_{post_type}"
        elif post_type == "carousel":
            design_type = "instagram_carousel"
        else:
            design_type = "instagram_feed"

        title = f"Rusvel - {post.caption[:40]}..."
        return create_design(design_type=design_type, title=title)
    finally:
        repo.close()


def list_designs(limit: int = 10) -> list[dict]:
    """List recent designs."""
    resp = httpx.get(
        f"{CANVA_API_BASE}/designs",
        headers=_headers(),
        params={"query": "Rusvel", "ownership": "owned"},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    return data.get("items", [])[:limit]


# --- Folder Management ---

# Local cache: maps category name -> Canva folder ID
_FOLDER_CACHE_FILE = DATA_DIR / "canva_folders.json"


def _load_folder_cache() -> dict[str, str]:
    """Load the category -> folder_id mapping from disk."""
    if not _FOLDER_CACHE_FILE.exists():
        return {}
    try:
        return json.loads(_FOLDER_CACHE_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return {}


def _save_folder_cache(cache: dict[str, str]) -> None:
    """Save the category -> folder_id mapping to disk."""
    DATA_DIR.mkdir(exist_ok=True)
    _FOLDER_CACHE_FILE.write_text(json.dumps(cache, indent=2))


def create_folder(name: str, parent_folder_id: str = "root") -> dict:
    """Create a folder in Canva.

    Args:
        name: Folder name (1-255 chars)
        parent_folder_id: "root" for top-level, "uploads" for Uploads, or a folder ID

    Returns:
        Folder data dict with id, name, etc.
    """
    resp = httpx.post(
        f"{CANVA_API_BASE}/folders",
        headers=_headers(),
        json={"name": name, "parent_folder_id": parent_folder_id},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def move_asset_to_folder(item_id: str, folder_id: str) -> None:
    """Move an asset into a folder in Canva.

    Args:
        item_id: The asset ID to move
        folder_id: Destination folder ID
    """
    resp = httpx.post(
        f"{CANVA_API_BASE}/folders/move",
        headers=_headers(),
        json={"item_id": item_id, "to_folder_id": folder_id},
        timeout=15,
    )
    resp.raise_for_status()


def get_or_create_category_folder(category: str) -> str:
    """Get the Canva folder ID for a category, creating it if needed.

    Args:
        category: Media library category name

    Returns:
        Canva folder ID
    """
    cache = _load_folder_cache()

    if category in cache:
        return cache[category]

    folder_name = f"Rusvel - {category.replace('_', ' ').title()}"
    result = create_folder(folder_name)
    folder_id = result.get("folder", {}).get("id", result.get("id"))

    cache[category] = folder_id
    _save_folder_cache(cache)

    return folder_id
