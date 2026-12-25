"""
DNA Storage Brain (DSB) v1.0 binary container format.

Container layout:

    [Header][Stored Payload][Footer]

The stored payload is expected to be the result of compression and optional
error-correction processing. DNA encoding happens after this container is built.
"""

from __future__ import annotations

import json
import struct
import zlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path
from typing import Any, Union


MAGIC = b"DSB1"
FOOTER_MAGIC = b"DSBF"
FORMAT_VERSION = 1
SUPPORTED_FLAGS = 0

_HEADER_STRUCT = struct.Struct(">4sBBHBBBBQQBH")
_FOOTER_STRUCT = struct.Struct(">4sII")

BytesLike = Union[bytes, bytearray, memoryview]


class ContainerError(Exception):
    """Base exception for DSB container errors."""


class ContainerFormatError(ContainerError):
    """Raised when container bytes are malformed or corrupted."""


class ContainerValidationError(ContainerError):
    """Raised when invalid values are used to build a container."""


class UnsupportedFeatureError(ContainerError):
    """Raised when a container requires an unsupported feature."""


class CompressionMethod(IntEnum):
    NONE = 0
    ZLIB = 1
    GZIP = 2
    LZMA = 3


class ErrorCorrectionMethod(IntEnum):
    NONE = 0
    REED_SOLOMON = 1
    REPETITION = 2


class ChecksumAlgorithm(IntEnum):
    CRC32 = 1


_COMPRESSION_NAMES = {
    "none": CompressionMethod.NONE,
    "zlib": CompressionMethod.ZLIB,
    "gzip": CompressionMethod.GZIP,
    "lzma": CompressionMethod.LZMA,
}

_ECC_NAMES = {
    "none": ErrorCorrectionMethod.NONE,
    "reed_solomon": ErrorCorrectionMethod.REED_SOLOMON,
    "reed-solomon": ErrorCorrectionMethod.REED_SOLOMON,
    "repetition": ErrorCorrectionMethod.REPETITION,
}

_CHECKSUM_NAMES = {
    "crc32": ChecksumAlgorithm.CRC32,
}


def _require_unsigned_integer(name: str, value: int, maximum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ContainerValidationError(f"{name} must be an integer.")

    if not 0 <= value <= maximum:
        raise ContainerValidationError(
            f"{name} must be between 0 and {maximum}, received {value}."
        )


def _coerce_enum(
    value: IntEnum | str | int,
    enum_type: type[IntEnum],
    names: Mapping[str, IntEnum],
    field_name: str,
) -> IntEnum:
    if isinstance(value, enum_type):
        return value

    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in names:
            return names[normalized]

        raise ContainerValidationError(
            f"Unsupported {field_name}: {value!r}. "
            f"Supported values: {', '.join(sorted(set(names)))}."
        )

    try:
        return enum_type(value)
    except (TypeError, ValueError) as error:
        raise ContainerValidationError(
            f"Unsupported {field_name}: {value!r}."
        ) from error


def _crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


@dataclass(frozen=True)
class ContainerHeader:
    """
    Immutable metadata stored before the DSB payload.

    `original_size` is the input file size before compression and ECC.
    `stored_size` is the byte length of the payload inside this container.
    `padding_bits` records zero bits added later by the DNA encoder, from 0 to 7.
    """

    compression: CompressionMethod = CompressionMethod.NONE
    ecc: ErrorCorrectionMethod = ErrorCorrectionMethod.NONE
    original_size: int = 0
    stored_size: int = 0
    padding_bits: int = 0
    checksum_algorithm: ChecksumAlgorithm = ChecksumAlgorithm.CRC32
    metadata: Mapping[str, Any] = field(default_factory=dict)
    version: int = FORMAT_VERSION
    flags: int = SUPPORTED_FLAGS

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "compression",
            _coerce_enum(
                self.compression,
                CompressionMethod,
                _COMPRESSION_NAMES,
                "compression method",
            ),
        )
        object.__setattr__(
            self,
            "ecc",
            _coerce_enum(
                self.ecc,
                ErrorCorrectionMethod,
                _ECC_NAMES,
                "ECC method",
            ),
        )
        object.__setattr__(
            self,
            "checksum_algorithm",
            _coerce_enum(
                self.checksum_algorithm,
                ChecksumAlgorithm,
                _CHECKSUM_NAMES,
                "checksum algorithm",
            ),
        )
        object.__setattr__(self, "metadata", dict(self.metadata))
        self.validate()

    def validate(self) -> None:
        _require_unsigned_integer("version", self.version, 0xFF)

        if self.version != FORMAT_VERSION:
            raise UnsupportedFeatureError(
                f"DSB version {self.version} is not supported. "
                f"This implementation supports version {FORMAT_VERSION}."
            )

        _require_unsigned_integer("flags", self.flags, 0xFF)
        if self.flags != SUPPORTED_FLAGS:
            raise UnsupportedFeatureError(
                f"Unsupported DSB header flags: 0x{self.flags:02X}."
            )

        _require_unsigned_integer("original_size", self.original_size, 0xFFFFFFFFFFFFFFFF)
        _require_unsigned_integer("stored_size", self.stored_size, 0xFFFFFFFFFFFFFFFF)
        _require_unsigned_integer("padding_bits", self.padding_bits, 7)

        self._metadata_bytes()

    def _metadata_bytes(self) -> bytes:
        if not isinstance(self.metadata, Mapping):
            raise ContainerValidationError("metadata must be a mapping.")

        metadata = dict(self.metadata)

        if any(not isinstance(key, str) for key in metadata):
            raise ContainerValidationError("Every metadata key must be a string.")

        try:
            encoded = json.dumps(
                metadata,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
        except (TypeError, ValueError) as error:
            raise ContainerValidationError(
                "metadata must contain JSON-serializable values."
            ) from error

        maximum_metadata_size = 0xFFFF - _HEADER_STRUCT.size
        if len(encoded) > maximum_metadata_size:
            raise ContainerValidationError(
                f"metadata is too large ({len(encoded)} bytes); maximum is "
                f"{maximum_metadata_size} bytes."
            )

        return encoded

    @property
    def header_size(self) -> int:
        return _HEADER_STRUCT.size + len(self._metadata_bytes())

    def to_bytes(self) -> bytes:
        """Serialize this header into its binary DSB representation."""
        self.validate()
        metadata_bytes = self._metadata_bytes()

        return _HEADER_STRUCT.pack(
            MAGIC,
            self.version,
            self.flags,
            self.header_size,
            int(self.compression),
            int(self.ecc),
            int(self.checksum_algorithm),
            0,
            self.original_size,
            self.stored_size,
            self.padding_bits,
            len(metadata_bytes),
        ) + metadata_bytes

    @classmethod
    def from_bytes(cls, data: BytesLike) -> "ContainerHeader":
        """Parse a DSB header from the beginning of a byte sequence."""
        raw_data = bytes(data)

        if len(raw_data) < _HEADER_STRUCT.size:
            raise ContainerFormatError("Container is shorter than the DSB header.")

        (
            magic,
            version,
            flags,
            header_size,
            compression,
            ecc,
            checksum_algorithm,
            reserved,
            original_size,
            stored_size,
            padding_bits,
            metadata_size,
        ) = _HEADER_STRUCT.unpack_from(raw_data)

        if magic != MAGIC:
            raise ContainerFormatError(
                f"Invalid container magic {magic!r}; expected {MAGIC!r}."
            )

        if reserved != 0:
            raise ContainerFormatError("Header reserved byte must be zero.")

        if header_size < _HEADER_STRUCT.size:
            raise ContainerFormatError("Header size is smaller than the fixed header.")

        if header_size != _HEADER_STRUCT.size + metadata_size:
            raise ContainerFormatError(
                "Header size and metadata size fields do not agree."
            )

        if len(raw_data) < header_size:
            raise ContainerFormatError("Container ends before the header is complete.")

        metadata_bytes = raw_data[_HEADER_STRUCT.size:header_size]

        try:
            metadata = json.loads(metadata_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ContainerFormatError("Header metadata is not valid UTF-8 JSON.") from error

        if not isinstance(metadata, dict):
            raise ContainerFormatError("Header metadata must be a JSON object.")

        try:
            return cls(
                version=version,
                flags=flags,
                compression=CompressionMethod(compression),
                ecc=ErrorCorrectionMethod(ecc),
                checksum_algorithm=ChecksumAlgorithm(checksum_algorithm),
                original_size=original_size,
                stored_size=stored_size,
                padding_bits=padding_bits,
                metadata=metadata,
            )
        except ValueError as error:
            raise UnsupportedFeatureError(
                "Container uses an unknown compression, ECC, or checksum method."
            ) from error


@dataclass(frozen=True)
class ContainerFooter:
    """Integrity information stored after the payload."""

    header_checksum: int
    payload_checksum: int

    def __post_init__(self) -> None:
        _require_unsigned_integer("header_checksum", self.header_checksum, 0xFFFFFFFF)
        _require_unsigned_integer("payload_checksum", self.payload_checksum, 0xFFFFFFFF)

    def to_bytes(self) -> bytes:
        return _FOOTER_STRUCT.pack(
            FOOTER_MAGIC,
            self.header_checksum,
            self.payload_checksum,
        )

    @classmethod
    def from_bytes(cls, data: BytesLike) -> "ContainerFooter":
        raw_data = bytes(data)

        if len(raw_data) != _FOOTER_STRUCT.size:
            raise ContainerFormatError("Footer has an invalid size.")

        magic, header_checksum, payload_checksum = _FOOTER_STRUCT.unpack(raw_data)

        if magic != FOOTER_MAGIC:
            raise ContainerFormatError(
                f"Invalid footer magic {magic!r}; expected {FOOTER_MAGIC!r}."
            )

        return cls(
            header_checksum=header_checksum,
            payload_checksum=payload_checksum,
        )


@dataclass(frozen=True)
class DSBContainer:
    """
    A complete DSB1 container.

    The payload must already be compressed and ECC-protected, if those methods
    are selected in the header. This class does not perform compression or ECC.
    """

    header: ContainerHeader
    payload: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.header, ContainerHeader):
            raise ContainerValidationError("header must be a ContainerHeader.")

        if not isinstance(self.payload, (bytes, bytearray, memoryview)):
            raise ContainerValidationError("payload must be bytes-like.")

        payload = bytes(self.payload)
        object.__setattr__(self, "payload", payload)

        if self.header.stored_size != len(payload):
            raise ContainerValidationError(
                "header.stored_size must exactly match the payload length."
            )

    @classmethod
    def create(
        cls,
        stored_payload: BytesLike,
        *,
        original_size: int,
        compression: CompressionMethod | str | int = CompressionMethod.NONE,
        ecc: ErrorCorrectionMethod | str | int = ErrorCorrectionMethod.NONE,
        padding_bits: int = 0,
        metadata: Mapping[str, Any] | None = None,
    ) -> "DSBContainer":
        """
        Build a container from an already processed payload.

        Example metadata:
            {"filename": "photo.jpg", "media_type": "image/jpeg"}
        """
        payload = bytes(stored_payload)

        header = ContainerHeader(
            compression=compression,
            ecc=ecc,
            original_size=original_size,
            stored_size=len(payload),
            padding_bits=padding_bits,
            metadata={} if metadata is None else metadata,
        )

        return cls(header=header, payload=payload)

    @property
    def footer(self) -> ContainerFooter:
        """Return freshly calculated integrity checksums for this container."""
        header_bytes = self.header.to_bytes()

        if self.header.checksum_algorithm != ChecksumAlgorithm.CRC32:
            raise UnsupportedFeatureError(
                f"Unsupported checksum algorithm: {self.header.checksum_algorithm}."
            )

        return ContainerFooter(
            header_checksum=_crc32(header_bytes),
            payload_checksum=_crc32(self.payload),
        )

    def validate(self) -> None:
        """Validate all internal fields and checksum configuration."""
        self.header.validate()

        if len(self.payload) != self.header.stored_size:
            raise ContainerValidationError(
                "Payload length does not match header.stored_size."
            )

        if self.header.checksum_algorithm != ChecksumAlgorithm.CRC32:
            raise UnsupportedFeatureError(
                f"Unsupported checksum algorithm: {self.header.checksum_algorithm}."
            )

    def to_bytes(self) -> bytes:
        """Serialize the complete container as binary-safe bytes."""
        self.validate()
        header_bytes = self.header.to_bytes()
        return header_bytes + self.payload + self.footer.to_bytes()

    def write(self, path: str | Path) -> None:
        """Write the serialized container to a .dsb file."""
        Path(path).write_bytes(self.to_bytes())

    @classmethod
    def from_bytes(cls, data: BytesLike) -> "DSBContainer":
        """
        Parse and verify a complete DSB1 container.

        Raises ContainerFormatError when sizes, magic values, or checksums fail.
        """
        raw_data = bytes(data)

        if len(raw_data) < _HEADER_STRUCT.size + _FOOTER_STRUCT.size:
            raise ContainerFormatError("Container is too short to be valid.")

        header = ContainerHeader.from_bytes(raw_data)
        header_bytes = raw_data[:header.header_size]

        payload_start = header.header_size
        payload_end = payload_start + header.stored_size
        expected_total_size = payload_end + _FOOTER_STRUCT.size

        if len(raw_data) != expected_total_size:
            raise ContainerFormatError(
                f"Container size mismatch: expected {expected_total_size} bytes "
                f"from its header, received {len(raw_data)} bytes."
            )

        payload = raw_data[payload_start:payload_end]
        footer = ContainerFooter.from_bytes(raw_data[payload_end:])

        if header.checksum_algorithm != ChecksumAlgorithm.CRC32:
            raise UnsupportedFeatureError(
                f"Unsupported checksum algorithm: {header.checksum_algorithm}."
            )

        expected_header_checksum = _crc32(header_bytes)
        if footer.header_checksum != expected_header_checksum:
            raise ContainerFormatError(
                "Header checksum verification failed; the header is corrupted."
            )

        expected_payload_checksum = _crc32(payload)
        if footer.payload_checksum != expected_payload_checksum:
            raise ContainerFormatError(
                "Payload checksum verification failed; the payload is corrupted."
            )

        return cls(header=header, payload=payload)

    @classmethod
    def read(cls, path: str | Path) -> "DSBContainer":
        """Load, parse, and validate a DSB container file."""
        return cls.from_bytes(Path(path).read_bytes())


def _self_test() -> None:
    original_data = b"DNA Storage Brain v1.0" * 100
    compressed_data = zlib.compress(original_data)

    container = DSBContainer.create(
        compressed_data,
        original_size=len(original_data),
        compression=CompressionMethod.ZLIB,
        ecc=ErrorCorrectionMethod.NONE,
        padding_bits=0,
        metadata={
            "filename": "example.txt",
            "media_type": "text/plain",
        },
    )

    encoded = container.to_bytes()
    restored = DSBContainer.from_bytes(encoded)

    assert restored.header.original_size == len(original_data)
    assert restored.header.compression == CompressionMethod.ZLIB
    assert restored.header.metadata["filename"] == "example.txt"
    assert zlib.decompress(restored.payload) == original_data

    corrupted = bytearray(encoded)
    corrupted[restored.header.header_size] ^= 0x01

    try:
        DSBContainer.from_bytes(corrupted)
    except ContainerFormatError:
        pass
    else:
        raise AssertionError("Corrupted payload was not detected.")

    print("DSB container self-test passed.")


if __name__ == "__main__":
    _self_test()