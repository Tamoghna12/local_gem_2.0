"""Database download and management."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from localgem.core.checksums import compute_sha256, verify_checksum
from localgem.core.logging import get_logger
from localgem.db.profiles import DatabaseInfo

logger = get_logger(__name__)


@dataclass
class InstalledDatabase:
    """Information about an installed database."""

    name: str
    path: Path
    version: str | None
    checksum: str
    size_bytes: int
    verified: bool

    @property
    def size_human(self) -> str:
        """Return human-readable size."""
        size = self.size_bytes
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"


class DatabaseManager:
    """Manages database downloads, verification, and installation."""

    def __init__(self, db_dir: Path):
        """Initialize database manager.

        Args:
            db_dir: Directory for database storage.
        """
        self.db_dir = db_dir
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.metadata_file = db_dir / "databases.json"
        self._metadata: dict = self._load_metadata()

    def _load_metadata(self) -> dict:
        """Load database metadata from disk."""
        if self.metadata_file.exists():
            return json.loads(self.metadata_file.read_text())
        return {"databases": {}}

    def _save_metadata(self) -> None:
        """Save database metadata to disk."""
        self.metadata_file.write_text(json.dumps(self._metadata, indent=2))

    def install_database(
        self,
        db_info: DatabaseInfo,
        *,
        force: bool = False,
        progress_callback: Callable[[float], None] | None = None,
    ) -> Path:
        """Download and install a database.

        Args:
            db_info: Database information.
            force: Force reinstall even if already installed.
            progress_callback: Optional callback for progress updates (0.0-1.0).

        Returns:
            Path to the installed database.

        Raises:
            Exception: If download or verification fails.
        """
        db_path = self.db_dir / db_info.name

        # Check if already installed
        if db_path.exists() and not force:
            if self._verify_database(db_info.name):
                logger.info(f"Database {db_info.name} already installed and verified")
                if progress_callback:
                    progress_callback(1.0)
                return db_path

        # Create temp directory for download
        temp_dir = self.db_dir / ".tmp"
        temp_dir.mkdir(exist_ok=True)
        temp_path = temp_dir / db_info.name

        try:
            # Download
            self._download_file(
                db_info.url,
                temp_path,
                progress_callback=progress_callback,
            )

            # Verify checksum if provided
            if db_info.expected_checksum:
                if not verify_checksum(temp_path, db_info.expected_checksum):
                    raise ValueError(f"Checksum mismatch for {db_info.name}")

            # Move to final location
            if db_path.exists():
                if db_path.is_dir():
                    shutil.rmtree(db_path)
                else:
                    db_path.unlink()

            shutil.move(str(temp_path), str(db_path))

            # Update metadata
            checksum = compute_sha256(db_path)
            self._metadata["databases"][db_info.name] = {
                "version": db_info.version,
                "checksum": checksum,
                "size_bytes": db_path.stat().st_size if db_path.is_file() else 0,
                "url": db_info.url,
            }
            self._save_metadata()

            logger.info(f"Installed database: {db_info.name}")
            return db_path

        finally:
            # Cleanup temp files
            if temp_path.exists():
                if temp_path.is_dir():
                    shutil.rmtree(temp_path)
                else:
                    temp_path.unlink()

    def _download_file(
        self,
        url: str,
        dest: Path,
        *,
        progress_callback: Callable[[float], None] | None = None,
    ) -> None:
        """Download a file from URL.

        Args:
            url: URL to download from.
            dest: Destination path.
            progress_callback: Optional progress callback.
        """
        dest.parent.mkdir(parents=True, exist_ok=True)

        with httpx.stream("GET", url, follow_redirects=True, timeout=300) as response:
            response.raise_for_status()

            total = int(response.headers.get("content-length", 0))
            downloaded = 0

            with open(dest, "wb") as f:
                for chunk in response.iter_bytes(chunk_size=8192):
                    f.write(chunk)
                    downloaded += len(chunk)

                    if progress_callback and total > 0:
                        progress_callback(downloaded / total)

    def _verify_database(self, name: str) -> bool:
        """Verify a database's integrity.

        Args:
            name: Database name.

        Returns:
            True if database is valid.
        """
        if name not in self._metadata.get("databases", {}):
            return False

        db_path = self.db_dir / name
        if not db_path.exists():
            return False

        expected = self._metadata["databases"][name].get("checksum")
        if not expected:
            return True  # No checksum to verify

        try:
            return verify_checksum(db_path, expected)
        except Exception:
            return False

    def list_installed(self) -> list[InstalledDatabase]:
        """List all installed databases.

        Returns:
            List of InstalledDatabase objects.
        """
        installed = []

        for name, info in self._metadata.get("databases", {}).items():
            db_path = self.db_dir / name
            if db_path.exists():
                installed.append(InstalledDatabase(
                    name=name,
                    path=db_path,
                    version=info.get("version"),
                    checksum=info.get("checksum", ""),
                    size_bytes=info.get("size_bytes", 0),
                    verified=self._verify_database(name),
                ))

        return installed

    def verify_all(self) -> list[tuple[str, bool, str]]:
        """Verify all installed databases.

        Returns:
            List of (name, is_valid, message) tuples.
        """
        results = []

        for name in self._metadata.get("databases", {}).keys():
            db_path = self.db_dir / name

            if not db_path.exists():
                results.append((name, False, "File not found"))
            elif self._verify_database(name):
                results.append((name, True, "Checksum verified"))
            else:
                results.append((name, False, "Checksum mismatch"))

        return results

    def remove_database(self, name: str) -> None:
        """Remove a database.

        Args:
            name: Database name.
        """
        db_path = self.db_dir / name

        if db_path.exists():
            if db_path.is_dir():
                shutil.rmtree(db_path)
            else:
                db_path.unlink()

        if name in self._metadata.get("databases", {}):
            del self._metadata["databases"][name]
            self._save_metadata()

        logger.info(f"Removed database: {name}")

    def remove_all(self) -> None:
        """Remove all databases."""
        for name in list(self._metadata.get("databases", {}).keys()):
            self.remove_database(name)

    def clean_cache(self) -> None:
        """Clean temporary files and cache."""
        temp_dir = self.db_dir / ".tmp"
        if temp_dir.exists():
            shutil.rmtree(temp_dir)
            logger.info("Cleaned temporary files")

    def repair_invalid(
        self,
        progress_callback: Callable[[str, float], None] | None = None,
    ) -> list[tuple[str, bool, str]]:
        """Repair invalid databases by re-downloading them.

        Args:
            progress_callback: Optional callback(db_name, progress) for updates.

        Returns:
            List of (name, success, message) tuples for each repair attempt.
        """
        results: list[tuple[str, bool, str]] = []

        for name, info in list(self._metadata.get("databases", {}).items()):
            db_path = self.db_dir / name

            # Check if repair is needed
            if db_path.exists() and self._verify_database(name):
                continue  # Already valid

            url = info.get("url")
            if not url:
                results.append((name, False, "No URL stored - cannot repair"))
                continue

            # Create DatabaseInfo for re-download
            db_info = DatabaseInfo(
                name=name,
                description=f"Repairing {name}",
                url=url,
                version=info.get("version"),
                expected_checksum=info.get("checksum"),
            )

            try:
                # Re-download with force=True
                self.install_database(
                    db_info,
                    force=True,
                    progress_callback=lambda p: (
                        progress_callback(name, p) if progress_callback else None
                    ),
                )
                results.append((name, True, "Repaired successfully"))
                logger.info(f"Repaired database: {name}")
            except Exception as e:
                results.append((name, False, f"Repair failed: {e}"))
                logger.error(f"Failed to repair database {name}: {e}")

        return results

    def get_database_path(self, name: str) -> Path | None:
        """Get the path to an installed database.

        Args:
            name: Database name.

        Returns:
            Path to database or None if not installed.
        """
        db_path = self.db_dir / name
        if db_path.exists() and name in self._metadata.get("databases", {}):
            return db_path
        return None
