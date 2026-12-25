"""
Decompression engine for DNA Storage Brain v1.0.

This reverses compression performed by compressor.py after a DSB payload has
been recovered and ECC-decoded.
"""

from __future__ import annotations

import gzip
import lzma
import zlib
from dataclasses import dataclass
from typing import Union

try:
    from .container import CompressionMethod
except ImportError:
    from container import CompressionMethod


BytesLike = Union[bytes, bytearray, memoryview]


class DecompressionError(Exception):
    """Base exception for decompression-related errors."""


class UnsupportedDecompressionError(DecompressionError):
    """Raised when an unsupported compression method is requested."""


class DecompressionOperationError(DecompressionError):
    """Raised when compressed data cannot be decompressed."""


@dataclass(frozen=True)
class DecompressionResult:
    """The result of decompressing a DSB payload."""

    data: bytes
    method: CompressionMethod
    stored_size: int

    @property
    def original_size(self) -> int:
        """Number of bytes after decompression."""
        return len(self.data)


_METHOD_NAMES = {
    "none": CompressionMethod.NONE,
    "zlib": CompressionMethod.ZLIB,
    "gzip": CompressionMethod.GZIP,
    "lzma": CompressionMethod.LZMA,
}


def _as_bytes(data: BytesLike) -> bytes:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("data must be bytes-like.")

    return bytes(data)


def normalize_method(
    method: CompressionMethod | str | int,
) -> CompressionMethod:
    """Convert a compression name or numeric code into CompressionMethod."""
    if isinstance(method, CompressionMethod):
        return method

    if isinstance(method, str):
        normalized = method.strip().lower()

        try:
            return _METHOD_NAMES[normalized]
        except KeyError as error:
            raise UnsupportedDecompressionError(
                f"Unsupported compression method: {method!r}."
            ) from error

    try:
        return CompressionMethod(method)
    except (TypeError, ValueError) as error:
        raise UnsupportedDecompressionError(
            f"Unsupported compression method: {method!r}."
        ) from error


def decompress(
    data: BytesLike,
    method: CompressionMethod | str | int = CompressionMethod.NONE,
    *,
    expected_size: int | None = None,
) -> DecompressionResult:
    """
    Decompress a binary-safe payload.

    `expected_size` is optional but recommended when reading a DSB container.
    It should be the original size recorded in the container header.
    """
    compressed_data = _as_bytes(data)
    normalized_method = normalize_method(method)

    if expected_size is not None:
        if isinstance(expected_size, bool) or not isinstance(expected_size, int):
            raise TypeError("expected_size must be an integer or None.")

        if expected_size < 0:
            raise ValueError("expected_size cannot be negative.")

    try:
        if normalized_method == CompressionMethod.NONE:
            decompressed_data = compressed_data
        elif normalized_method == CompressionMethod.ZLIB:
            decompressed_data = zlib.decompress(compressed_data)
        elif normalized_method == CompressionMethod.GZIP:
            decompressed_data = gzip.decompress(compressed_data)
        elif normalized_method == CompressionMethod.LZMA:
            decompressed_data = lzma.decompress(compressed_data)
        else:
            raise UnsupportedDecompressionError(
                f"Unsupported compression method code: {int(normalized_method)}."
            )
    except (OSError, EOFError, lzma.LZMAError, zlib.error, ValueError) as error:
        raise DecompressionOperationError(
            f"Failed to decompress data using {normalized_method.name.lower()}."
        ) from error

    result = DecompressionResult(
        data=decompressed_data,
        method=normalized_method,
        stored_size=len(compressed_data),
    )

    if expected_size is not None and result.original_size != expected_size:
        raise DecompressionOperationError(
            f"Decompressed size mismatch: expected {expected_size} bytes, "
            f"received {result.original_size} bytes."
        )

    return result


def _self_test() -> None:
    original_data = b"DNA Storage Brain v1.0\n" * 1_000

    zlib_data = zlib.compress(original_data)
    gzip_data = gzip.compress(original_data)
    lzma_data = lzma.compress(original_data)

    assert decompress(
        zlib_data,
        "zlib",
        expected_size=len(original_data),
    ).data == original_data

    assert decompress(
        gzip_data,
        "gzip",
        expected_size=len(original_data),
    ).data == original_data

    assert decompress(
        lzma_data,
        "lzma",
        expected_size=len(original_data),
    ).data == original_data

    assert decompress(
        original_data,
        "none",
        expected_size=len(original_data),
    ).data == original_data

    try:
        decompress(zlib_data, "zlib", expected_size=1)
    except DecompressionOperationError:
        pass
    else:
        raise AssertionError("Incorrect expected size was not detected.")

    print("Decompressor self-test passed.")


if __name__ == "__main__":
    _self_test()