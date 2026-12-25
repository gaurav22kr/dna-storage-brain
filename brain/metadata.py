"""
File metadata handling for DNA Storage Brain v1.0.

Metadata is stored as JSON-compatible values inside the DSB container header.
Only the file name is stored; absolute source paths are intentionally excluded.
"""

from __future__ import annotations

import mimetypes
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


METADATA_SCHEMA_VERSION = 1
MAX_FILENAME_LENGTH = 255
MAX_MEDIA_TYPE_LENGTH = 255


class MetadataError(Exception):
    """Base exception for metadata-related errors."""


class MetadataValidationError(MetadataError):
    """Raised when metadata contains invalid values."""


def _validate_uint64(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise MetadataValidationError(f"{name} must be an integer.")

    if not 0 <= value <= 0xFFFFFFFFFFFFFFFF:
        raise MetadataValidationError(
            f"{name} must be between 0 and 18,446,744,073,709,551,615."
        )


def _validate_text(name: str, value: str, maximum_length: int) -> None:
    if not isinstance(value, str):
        raise MetadataValidationError(f"{name} must be a string.")

    if len(value) > maximum_length:
        raise MetadataValidationError(
            f"{name} cannot exceed {maximum_length} characters."
        )

    if any(ord(character) < 32 for character in value):
        raise MetadataValidationError(
            f"{name} cannot contain control characters."
        )


def _validate_filename(filename: str) -> None:
    _validate_text("filename", filename, MAX_FILENAME_LENGTH)

    if not filename:
        raise MetadataValidationError("filename cannot be empty.")

    if "/" in filename or "\\" in filename:
        raise MetadataValidationError(
            "filename must not contain a directory path."
        )

    if filename in {".", ".."}:
        raise MetadataValidationError("filename cannot be '.' or '..'.")


def _validate_timestamp(name: str, value: str | None) -> None:
    if value is None:
        return

    _validate_text(name, value, 40)

    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise MetadataValidationError(
            f"{name} must be an ISO 8601 timestamp."
        ) from error

    if parsed.tzinfo is None:
        raise MetadataValidationError(
            f"{name} must include a UTC timezone offset."
        )


def _utc_timestamp(timestamp: float) -> str:
    return (
        datetime.fromtimestamp(timestamp, tz=timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def detect_media_type(filename: str | Path) -> str:
    """
    Determine a best-effort media type from a file name or path.

    Returns "application/octet-stream" when no type can be inferred.
    """
    media_type, _ = mimetypes.guess_type(str(filename), strict=False)
    return media_type or "application/octet-stream"


@dataclass(frozen=True)
class FileMetadata:
    """
    Metadata describing the original file before DSB processing.

    `attributes` is available for optional application-specific JSON-compatible
    values, such as a user label or import source.
    """

    filename: str
    original_size: int
    media_type: str = "application/octet-stream"
    extension: str = ""
    modified_utc: str | None = None
    attributes: Mapping[str, Any] = field(default_factory=dict)
    schema_version: int = METADATA_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "attributes", dict(self.attributes))
        self.validate()

    def validate(self) -> None:
        if self.schema_version != METADATA_SCHEMA_VERSION:
            raise MetadataValidationError(
                f"Unsupported metadata schema version: {self.schema_version}."
            )

        _validate_filename(self.filename)
        _validate_uint64("original_size", self.original_size)
        _validate_text("media_type", self.media_type, MAX_MEDIA_TYPE_LENGTH)
        _validate_text("extension", self.extension, MAX_FILENAME_LENGTH)
        _validate_timestamp("modified_utc", self.modified_utc)

        if self.extension and not self.extension.startswith("."):
            raise MetadataValidationError(
                "extension must start with a period, such as '.txt'."
            )

        if not isinstance(self.attributes, Mapping):
            raise MetadataValidationError("attributes must be a mapping.")

        if any(not isinstance(key, str) for key in self.attributes):
            raise MetadataValidationError(
                "Every attributes key must be a string."
            )

        self.to_dict()

    def to_dict(self) -> dict[str, Any]:
        """
        Return JSON-compatible metadata for ContainerHeader.metadata.
        """
        metadata = {
            "metadata_schema_version": self.schema_version,
            "filename": self.filename,
            "original_size": self.original_size,
            "media_type": self.media_type,
            "extension": self.extension,
            "modified_utc": self.modified_utc,
            "attributes": dict(self.attributes),
        }

        try:
            import json

            json.dumps(metadata, ensure_ascii=False)
        except (TypeError, ValueError) as error:
            raise MetadataValidationError(
                "attributes must contain JSON-serializable values."
            ) from error

        return metadata

    @classmethod
    def from_dict(cls, metadata: Mapping[str, Any]) -> "FileMetadata":
        """Create FileMetadata from DSB container header metadata."""
        if not isinstance(metadata, Mapping):
            raise MetadataValidationError("metadata must be a mapping.")

        try:
            return cls(
                schema_version=metadata.get(
                    "metadata_schema_version",
                    METADATA_SCHEMA_VERSION,
                ),
                filename=metadata["filename"],
                original_size=metadata["original_size"],
                media_type=metadata.get(
                    "media_type",
                    "application/octet-stream",
                ),
                extension=metadata.get("extension", ""),
                modified_utc=metadata.get("modified_utc"),
                attributes=metadata.get("attributes", {}),
            )
        except KeyError as error:
            raise MetadataValidationError(
                f"Required metadata field is missing: {error.args[0]!r}."
            ) from error

    @classmethod
    def from_file(cls, path: str | Path) -> "FileMetadata":
        """
        Build metadata from an existing regular file.

        The absolute path is never included in the returned metadata.
        """
        file_path = Path(path)

        if not file_path.exists():
            raise FileNotFoundError(f"File does not exist: {file_path}")

        if not file_path.is_file():
            raise MetadataValidationError(
                f"Metadata can only be created for a regular file: {file_path}"
            )

        file_stats = file_path.stat()
        filename = file_path.name

        return cls(
            filename=filename,
            original_size=file_stats.st_size,
            media_type=detect_media_type(filename),
            extension=file_path.suffix.lower(),
            modified_utc=_utc_timestamp(file_stats.st_mtime),
        )

    def matches_size(self, size: int) -> bool:
        """Return True when the supplied original file size matches metadata."""
        _validate_uint64("size", size)
        return self.original_size == size


def _self_test() -> None:
    metadata = FileMetadata(
        filename="example.txt",
        original_size=1234,
        media_type="text/plain",
        extension=".txt",
        modified_utc="2026-08-07T12:00:00Z",
        attributes={"project": "DNA Storage Brain"},
    )

    serialized = metadata.to_dict()
    restored = FileMetadata.from_dict(serialized)

    assert restored == metadata
    assert restored.matches_size(1234)
    assert not restored.matches_size(1235)
    assert detect_media_type("photo.jpg") == "image/jpeg"

    print("Metadata self-test passed.")


if __name__ == "__main__":
    _self_test()