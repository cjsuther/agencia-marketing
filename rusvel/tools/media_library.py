"""Media library for organizing and uploading Rusvel's photos and videos."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from rusvel.db.database import MediaAssetDB, get_session, init_db

SUPPORTED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
SUPPORTED_VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv"}
SUPPORTED_EXTS = SUPPORTED_IMAGE_EXTS | SUPPORTED_VIDEO_EXTS

CATEGORIES = ["panchos", "local", "panchup", "bebidas", "clientes", "videos", "logo", "vinos", "bingo_musical", "cumpleanos", "otros"]


class MediaLibrary:
    def __init__(self, session: Session | None = None):
        self.session = session or get_session()

    def scan_directory(self, directory: str, category: str = "otros") -> list[dict]:
        """Scan a directory for media files and add them to the library.

        Args:
            directory: Path to the directory to scan
            category: Category to assign to found files

        Returns:
            List of dicts with info about found files
        """
        if category not in CATEGORIES:
            raise ValueError(f"Invalid category: {category}. Use: {CATEGORIES}")

        dir_path = Path(directory)
        if not dir_path.exists():
            raise FileNotFoundError(f"Directory not found: {directory}")

        results = []
        for file_path in sorted(dir_path.iterdir()):
            if file_path.suffix.lower() not in SUPPORTED_EXTS:
                continue

            # Check if already in library
            existing = (
                self.session.query(MediaAssetDB)
                .filter(MediaAssetDB.local_path == str(file_path))
                .first()
            )
            if existing:
                results.append({"file": file_path.name, "status": "already_exists", "id": existing.id})
                continue

            media_type = "video" if file_path.suffix.lower() in SUPPORTED_VIDEO_EXTS else "image"

            asset = MediaAssetDB(
                filename=file_path.name,
                local_path=str(file_path),
                category=category,
                tags_json=[category],
                media_type=media_type,
                uploaded_to_canva=0,
            )
            self.session.add(asset)
            self.session.commit()
            results.append({"file": file_path.name, "status": "added", "id": asset.id, "type": media_type})

        return results

    def scan_nested_directory(self, base_directory: str) -> list[dict]:
        """Scan a directory with category subdirectories.

        Expected structure:
            base_dir/
                panchos/
                local/
                panchup/
                bebidas/
                ...

        Subdirectory names are used as categories.
        """
        base_path = Path(base_directory)
        if not base_path.exists():
            raise FileNotFoundError(f"Directory not found: {base_directory}")

        all_results = []
        for subdir in sorted(base_path.iterdir()):
            if not subdir.is_dir():
                continue
            category = subdir.name.lower().replace("ñ", "n").replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
            if category not in CATEGORIES:
                category = "otros"
            results = self.scan_directory(str(subdir), category)
            all_results.extend(results)

        return all_results

    def add_file(self, file_path: str, category: str, tags: list[str] | None = None) -> MediaAssetDB:
        """Add a single file to the library."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        media_type = "video" if path.suffix.lower() in SUPPORTED_VIDEO_EXTS else "image"
        all_tags = [category] + (tags or [])

        asset = MediaAssetDB(
            filename=path.name,
            local_path=str(path),
            category=category,
            tags_json=all_tags,
            media_type=media_type,
            uploaded_to_canva=0,
        )
        self.session.add(asset)
        self.session.commit()
        return asset

    def get_by_category(self, category: str) -> list[MediaAssetDB]:
        """Get all assets in a category."""
        return (
            self.session.query(MediaAssetDB)
            .filter(MediaAssetDB.category == category)
            .order_by(MediaAssetDB.created_at.desc())
            .all()
        )

    def get_by_id(self, asset_id: int) -> MediaAssetDB | None:
        return self.session.get(MediaAssetDB, asset_id)

    def get_not_uploaded(self) -> list[MediaAssetDB]:
        """Get assets not yet uploaded to Canva."""
        return (
            self.session.query(MediaAssetDB)
            .filter(MediaAssetDB.uploaded_to_canva == 0)
            .order_by(MediaAssetDB.created_at)
            .all()
        )

    def mark_uploaded(self, asset_id: int, canva_asset_id: str) -> bool:
        """Mark an asset as uploaded to Canva."""
        asset = self.session.get(MediaAssetDB, asset_id)
        if not asset:
            return False
        asset.canva_asset_id = canva_asset_id
        asset.uploaded_to_canva = 1
        self.session.commit()
        return True

    def get_all(self) -> list[MediaAssetDB]:
        return (
            self.session.query(MediaAssetDB)
            .order_by(MediaAssetDB.category, MediaAssetDB.created_at.desc())
            .all()
        )

    def search_by_tags(self, tags: list[str]) -> list[MediaAssetDB]:
        """Search assets that have any of the given tags."""
        # SQLite JSON search - check if any tag is in tags_json
        all_assets = self.get_all()
        results = []
        for asset in all_assets:
            asset_tags = asset.tags_json or []
            if any(tag in asset_tags for tag in tags):
                results.append(asset)
        return results

    def add_tags(self, asset_id: int, tags: list[str]) -> bool:
        """Add tags to an asset."""
        asset = self.session.get(MediaAssetDB, asset_id)
        if not asset:
            return False
        current_tags = asset.tags_json or []
        new_tags = list(set(current_tags + tags))
        asset.tags_json = new_tags
        self.session.commit()
        return True

    def upload_to_canva(self, asset_id: int) -> dict:
        """Upload a single asset to Canva and move it to the category folder."""
        from rusvel.tools.canva import upload_asset, get_or_create_category_folder, move_asset_to_folder

        asset = self.session.get(MediaAssetDB, asset_id)
        if not asset:
            raise ValueError(f"Asset #{asset_id} not found")
        if not asset.local_path:
            raise ValueError(f"Asset #{asset_id} has no local path")

        result = upload_asset(asset.local_path, asset.filename[:50])
        canva_id = result.get("id", "")
        self.mark_uploaded(asset_id, canva_id)

        # Move to category folder
        if canva_id and asset.category:
            try:
                folder_id = get_or_create_category_folder(asset.category)
                move_asset_to_folder(canva_id, folder_id)
            except Exception:
                pass  # Upload succeeded, folder move is best-effort

        return result

    def upload_all_to_canva(self) -> list[dict]:
        """Upload all pending assets to Canva."""
        pending = self.get_not_uploaded()
        results = []
        for asset in pending:
            try:
                result = self.upload_to_canva(asset.id)
                results.append({"id": asset.id, "file": asset.filename, "status": "uploaded", "canva_id": result.get("id")})
            except Exception as e:
                results.append({"id": asset.id, "file": asset.filename, "status": "error", "error": str(e)})
        return results

    def pick_image_for_post(self, caption: str) -> str | None:
        """Pick the best available public image URL for a post based on its caption.

        Matches caption keywords to media categories, then picks a random
        image from that category to avoid repeating the same photo.

        Returns:
            Public URL of the chosen image, or None if no images available.
        """
        import random

        caption_lower = caption.lower()

        # Map keywords to categories (ordered by specificity)
        keyword_map = [
            (["panchup", "standup", "stand up", "comedia", "show"], "panchup"),
            (["bingo", "musical"], "bingo_musical"),
            (["cumple", "cumpleaños", "birthday"], "cumpleanos"),
            (["vino", "vinos", "brindis", "copa", "vermú", "vermu"], "vinos"),
            (["pancho", "panchos", "hot dog", "salchicha", "criollo", "gourmet"], "panchos"),
            (["local", "restaurante", "saavedra", "esquina"], "local"),
            (["bebida", "limonada", "trago", "drink"], "bebidas"),
        ]

        # Find matching category
        matched_category = None
        for keywords, category in keyword_map:
            if any(kw in caption_lower for kw in keywords):
                matched_category = category
                break

        # Get assets with public URLs from matched category (or fallback to panchos)
        candidates = (
            self.session.query(MediaAssetDB)
            .filter(
                MediaAssetDB.public_url.isnot(None),
                MediaAssetDB.media_type == "image",
                MediaAssetDB.category == (matched_category or "panchos"),
            )
            .all()
        )

        # Fallback: any image with a public URL
        if not candidates:
            candidates = (
                self.session.query(MediaAssetDB)
                .filter(
                    MediaAssetDB.public_url.isnot(None),
                    MediaAssetDB.media_type == "image",
                )
                .all()
            )

        if not candidates:
            return None

        chosen = random.choice(candidates)
        return chosen.public_url

    def close(self) -> None:
        self.session.close()
