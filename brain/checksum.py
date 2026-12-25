"""
Checksum utilities for DNA Storage Brain v1.0.

DSB1 containers currently use CRC32 checksums for header and payload
integrity verification.
"""

from __future__ import annotations

import zlib
from enum import IntEnum
from typing import Union


BytesLike = Union[bytes, bytearray, memoryview]


class ChecksumError(Exception):
    """Base exception for checksum-related errors."""


class UnsupportedChecksumError(ChecksumError):
    """Raised when an unsupported checksum algorithm is requested."""


class ChecksumMismatchError(ChecksumError):
    """Raised when checksum verification fails."""


class ChecksumAlgorithm(IntEnum):
    CRC32 = 1


_ALGORITHM_NAMES = {
    "crc32": ChecksumAlgorithm.CRC32,
}


def _as_bytes(data: BytesLike) -> bytes:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("data must be bytes-like.")

    return bytes(data)


def normalize_algorithm(
    algorithm: ChecksumAlgorithm | str | int = ChecksumAlgorithm.CRC32,
) -> ChecksumAlgorithm:
    """Convert a checksum algorithm name or numeric code to an enum value."""
    if isinstance(algorithm, ChecksumAlgorithm):
        return algorithm

    if isinstance(algorithm, str):
        normalized = algorithm.strip().lower()

        try:
            return _ALGORITHM_NAMES[normalized]
        except KeyError as error:
            raise UnsupportedChecksumError(
                f"Unsupported checksum algorithm: {algorithm!r}."
            ) from error

    try:
        return ChecksumAlgorithm(algorithm)
    except (TypeError, ValueError) as error:
        raise UnsupportedChecksumError(
            f"Unsupported checksum algorithm: {algorithm!r}."
        ) from error


def crc32(data: BytesLike) -> int:
    """
    Calculate an unsigned CRC32 checksum.

    Returns:
        An integer between 0 and 4,294,967,295.
    """
    return zlib.crc32(_as_bytes(data)) & 0xFFFFFFFF


def calculate(
    data: BytesLike,
    algorithm: ChecksumAlgorithm | str | int = ChecksumAlgorithm.CRC32,
) -> int:
    """Calculate a checksum using the selected supported algorithm."""
    normalized_algorithm = normalize_algorithm(algorithm)

    if normalized_algorithm == ChecksumAlgorithm.CRC32:
        return crc32(data)

    raise UnsupportedChecksumError(
        f"Unsupported checksum algorithm: {normalized_algorithm!r}."
    )


def verify(
    data: BytesLike,
    expected_checksum: int,
    algorithm: ChecksumAlgorithm | str | int = ChecksumAlgorithm.CRC32,
) -> bool:
    """
    Return True when data matches its expected checksum.

    Raises:
        TypeError: If the expected checksum is not an integer.
        ValueError: If the expected checksum is outside the valid CRC32 range.
    """
    if isinstance(expected_checksum, bool) or not isinstance(expected_checksum, int):
        raise TypeError("expected_checksum must be an integer.")

    if not 0 <= expected_checksum <= 0xFFFFFFFF:
        raise ValueError(
            "expected_checksum must be between 0 and 4,294,967,295."
        )

    return calculate(data, algorithm) == expected_checksum


def verify_or_raise(
    data: BytesLike,
    expected_checksum: int,
    algorithm: ChecksumAlgorithm | str | int = ChecksumAlgorithm.CRC32,
    *,
    label: str = "Data",
) -> None:
    """
    Verify a checksum and raise ChecksumMismatchError when verification fails.
    """
    normalized_algorithm = normalize_algorithm(algorithm)
    actual_checksum = calculate(data, normalized_algorithm)

    if actual_checksum != expected_checksum:
        raise ChecksumMismatchError(
            f"{label} checksum mismatch: expected 0x{expected_checksum:08X}, "
            f"received 0x{actual_checksum:08X}."
        )


def format_checksum(checksum: int) -> str:
    """Format a CRC32 checksum as an eight-character uppercase hexadecimal value."""
    if isinstance(checksum, bool) or not isinstance(checksum, int):
        raise TypeError("checksum must be an integer.")

    if not 0 <= checksum <= 0xFFFFFFFF:
        raise ValueError("checksum must be between 0 and 4,294,967,295.")

    return f"{checksum:08X}"


def _self_test() -> None:
    data = b"DNA Storage Brain v1.0"

    expected_checksum = crc32(data)

    assert expected_checksum == calculate(data)
    assert verify(data, expected_checksum)
    assert not verify(data + b"!", expected_checksum)
    assert format_checksum(expected_checksum) == f"{expected_checksum:08X}"

    try:
        verify_or_raise(data + b"!", expected_checksum, label="Payload")
    except ChecksumMismatchError:
        pass
    else:
        raise AssertionError("Checksum mismatch was not detected.")

    print("Checksum self-test passed.")


if __name__ == "__main__":
    _self_test()