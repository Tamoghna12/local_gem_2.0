"""Database profiles for LocalGEM."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DatabaseInfo:
    """Information about a database to download."""

    name: str
    description: str
    url: str
    expected_checksum: str | None = None
    version: str | None = None
    size_bytes: int | None = None
    required_by: list[str] = field(default_factory=list)

    @property
    def size_human(self) -> str:
        """Return human-readable size."""
        if not self.size_bytes:
            return "unknown"
        for unit in ["B", "KB", "MB", "GB"]:
            if self.size_bytes < 1024:
                return f"{self.size_bytes:.1f} {unit}"
            self.size_bytes /= 1024  # type: ignore
        return f"{self.size_bytes:.1f} TB"


@dataclass
class DatabaseProfile:
    """A collection of databases for a specific use case."""

    name: str
    description: str
    databases: list[DatabaseInfo]


# CarveMe databases
CARVEME_UNIVERSAL = DatabaseInfo(
    name="carveme_universal",
    description="CarveMe universal model database",
    url="https://github.com/cdanielmachado/carveme/raw/master/carveme/data/input/bigg_models.csv",
    required_by=["carveme"],
    version="latest",
)

CARVEME_BIGG_GPRS = DatabaseInfo(
    name="carveme_bigg_gprs",
    description="BiGG model gene-protein-reaction rules",
    url="https://github.com/cdanielmachado/carveme/raw/master/carveme/data/input/bigg_gprs.csv",
    required_by=["carveme"],
    version="latest",
)

# gapseq databases
GAPSEQ_REACTIONS = DatabaseInfo(
    name="gapseq_reactions",
    description="gapseq reaction database",
    url="https://github.com/jotech/gapseq/raw/master/dat/seq/",
    required_by=["gapseq"],
    version="latest",
)

GAPSEQ_PATHWAYS = DatabaseInfo(
    name="gapseq_pathways",
    description="gapseq pathway database",
    url="https://github.com/jotech/gapseq/raw/master/dat/",
    required_by=["gapseq"],
    version="latest",
)

# Profile definitions
PROFILE_MINIMAL = DatabaseProfile(
    name="minimal",
    description="Minimal databases for testing (CarveMe only)",
    databases=[CARVEME_UNIVERSAL],
)

PROFILE_DEFAULT = DatabaseProfile(
    name="default",
    description="Standard databases for both pipelines",
    databases=[
        CARVEME_UNIVERSAL,
        CARVEME_BIGG_GPRS,
        GAPSEQ_REACTIONS,
        GAPSEQ_PATHWAYS,
    ],
)

PROFILE_FULL = DatabaseProfile(
    name="full",
    description="All available databases including optional ones",
    databases=[
        CARVEME_UNIVERSAL,
        CARVEME_BIGG_GPRS,
        GAPSEQ_REACTIONS,
        GAPSEQ_PATHWAYS,
    ],
)

PROFILES: dict[str, DatabaseProfile] = {
    "minimal": PROFILE_MINIMAL,
    "default": PROFILE_DEFAULT,
    "full": PROFILE_FULL,
}


def get_profile(name: str) -> DatabaseProfile:
    """Get a database profile by name.

    Args:
        name: Profile name (minimal, default, full).

    Returns:
        DatabaseProfile instance.

    Raises:
        ValueError: If profile name is not recognized.
    """
    if name not in PROFILES:
        valid = ", ".join(PROFILES.keys())
        raise ValueError(f"Unknown profile: {name}. Valid profiles: {valid}")
    return PROFILES[name]


def list_profiles() -> list[DatabaseProfile]:
    """List all available database profiles."""
    return list(PROFILES.values())
