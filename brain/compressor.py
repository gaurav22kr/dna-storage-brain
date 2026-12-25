"""
Compression engine for DNA Storage Brain v1.0.

This module compresses binary-safe bytes before they are placed into a DSB
container. Decompression will live in decompressor.py.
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


class CompressionError(Exception):
    """Base exception for compression-related errors."""


class UnsupportedCompressionError(CompressionError):
    """Raised when an unsupported compression method is requested."""


class CompressionOperationError(CompressionError):
    """Raised when compression fails."""


@dataclass(frozen=True)
class CompressionResult:
    """The result of compressing one byte sequence."""

    data: bytes
    method: CompressionMethod
    original_size: int

    @property
    def stored_size(self) -> int:
        """Number of bytes that should be stored in the DSB payload."""
        return len(self.data)

    @property
    def saved_bytes(self) -> int:
        """Number of bytes saved compared with the original data."""
        return self.original_size - self.stored_size

    @property
    def compression_ratio(self) -> float:
        """
        Stored size divided by original size.

        Returns 1.0 for an empty original payload.
        """
        if self.original_size == 0:
            return 1.0

        return self.stored_size / self.original_size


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
            raise UnsupportedCompressionError(
                f"Unsupported compression method: {method!r}."
            ) from error

    try:
        return CompressionMethod(method)
    except (TypeError, ValueError) as error:
        raise UnsupportedCompressionError(
            f"Unsupported compression method: {method!r}."
        ) from error


def _validate_level(method: CompressionMethod, level: int | None) -> None:
    if level is None:
        return

    if isinstance(level, bool) or not isinstance(level, int):
        raise TypeError("compression level must be an integer or None.")

    if method == CompressionMethod.NONE:
        raise ValueError("Compression level cannot be used with method 'none'.")

    if not 0 <= level <= 9:
        raise ValueError("compression level must be between 0 and 9.")


def _compress_with_method(
    data: bytes,
    method: CompressionMethod,
    level: int | None,
) -> bytes:
    try:
        if method == CompressionMethod.NONE:
            return data

        if method == CompressionMethod.ZLIB:
            return zlib.compress(data, zlib.Z_DEFAULT_COMPRESSION if level is None else level)

        if method == CompressionMethod.GZIP:
            return gzip.compress(data, compresslevel=9 if level is None else level)

        if method == CompressionMethod.LZMA:
            return lzma.compress(data, preset=6 if level is None else level)

    except (OSError, ValueError, lzma.LZMAError, zlib.error) as error:
        raise CompressionOperationError(
            f"Failed to compress data using {method.name.lower()}."
        ) from error

    raise UnsupportedCompressionError(
        f"Unsupported compression method code: {int(method)}."
    )


def compress(
    data: BytesLike,
    method: CompressionMethod | str | int = CompressionMethod.ZLIB,
    *,
    level: int | None = None,
) -> CompressionResult:
    """
    Compress bytes using one selected algorithm.

    Supported methods:
        - "none"
        - "zlib"
        - "gzip"
        - "lzma"
        - "auto" (chooses the smallest result, but never expands the data)
    """
    raw_data = _as_bytes(data)

    if isinstance(method, str) and method.strip().lower() == "auto":
        if level is not None:
            raise ValueError(
                "A compression level cannot be specified when method is 'auto'."
            )

        return compress_auto(raw_data)

    normalized_method = normalize_method(method)
    _validate_level(normalized_method, level)

    compressed_data = _compress_with_method(raw_data, normalized_method, level)

    return CompressionResult(
        data=compressed_data,
        method=normalized_method,
        original_size=len(raw_data),
    )


def compress_auto(data: BytesLike) -> CompressionResult:
    """
    Choose the smallest supported compressed result.

    If every algorithm produces data at least as large as the original input,
    this returns the uncompressed data with CompressionMethod.NONE.
    """
    raw_data = _as_bytes(data)

    best_result = CompressionResult(
        data=raw_data,
        method=CompressionMethod.NONE,
        original_size=len(raw_data),
    )

    for method in (
        CompressionMethod.ZLIB,
        CompressionMethod.GZIP,
        CompressionMethod.LZMA,
    ):
        candidate = compress(raw_data, method)

        if candidate.stored_size < best_result.stored_size:
            best_result = candidate

    return best_result


def _self_test() -> None:
    repetitive_data = b"DNA Storage Brain v1.0\n" * 1_000
    incompressible_data = bytes(range(256))

    zlib_result = compress(repetitive_data, "zlib")
    gzip_result = compress(repetitive_data, "gzip")
    lzma_result = compress(repetitive_data, "lzma")
    no_compression_result = compress(repetitive_data, "none")
    automatic_result = compress(repetitive_data, "auto")

    assert zlib_result.stored_size < len(repetitive_data)
    assert gzip_result.stored_size < len(repetitive_data)
    assert lzma_result.stored_size < len(repetitive_data)
    assert no_compression_result.data == repetitive_data
    assert automatic_result.stored_size <= len(repetitive_data)

    assert zlib.decompress(zlib_result.data) == repetitive_data
    assert gzip.decompress(gzip_result.data) == repetitive_data
    assert lzma.decompress(lzma_result.data) == repetitive_data

    small_result = compress_auto(incompressible_data)
    assert small_result.stored_size <= len(incompressible_data)

    print("Compressor self-test passed.")


if __name__ == "__main__":
    _self_test()