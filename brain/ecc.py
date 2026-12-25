"""
Error-correction coding for DNA Storage Brain v1.0.

The module provides a clean interface for later ECC upgrades. v1.0 includes:

- NONE: no error correction
- REPETITION: byte-level majority-vote recovery

Reed-Solomon is reserved in the DSB format but is not implemented here yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Union

try:
    from .container import ErrorCorrectionMethod
except ImportError:
    from container import ErrorCorrectionMethod


BytesLike = Union[bytes, bytearray, memoryview]


class ECCError(Exception):
    """Base exception for error-correction errors."""


class UnsupportedECCError(ECCError):
    """Raised when an unavailable ECC method is requested."""


class ECCValidationError(ECCError):
    """Raised when ECC parameters or payload sizes are invalid."""


class UncorrectableECCError(ECCError):
    """Raised when a damaged repetition block has no majority value."""


@dataclass(frozen=True)
class ECCEncodeResult:
    """Result of applying an ECC method to binary data."""

    data: bytes
    method: ErrorCorrectionMethod
    original_size: int
    parameters: Mapping[str, Any]

    @property
    def stored_size(self) -> int:
        """Number of bytes produced by the ECC encoder."""
        return len(self.data)

    @property
    def redundancy_bytes(self) -> int:
        """Number of additional bytes introduced by ECC."""
        return self.stored_size - self.original_size


@dataclass(frozen=True)
class ECCDecodeResult:
    """Result of decoding and correcting ECC-protected binary data."""

    data: bytes
    method: ErrorCorrectionMethod
    corrected_symbols: int
    parameters: Mapping[str, Any]


_METHOD_NAMES = {
    "none": ErrorCorrectionMethod.NONE,
    "repetition": ErrorCorrectionMethod.REPETITION,
    "reed_solomon": ErrorCorrectionMethod.REED_SOLOMON,
    "reed-solomon": ErrorCorrectionMethod.REED_SOLOMON,
}


def _as_bytes(data: BytesLike) -> bytes:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("data must be bytes-like.")

    return bytes(data)


def normalize_method(
    method: ErrorCorrectionMethod | str | int,
) -> ErrorCorrectionMethod:
    """Convert an ECC name or numeric code into ErrorCorrectionMethod."""
    if isinstance(method, ErrorCorrectionMethod):
        return method

    if isinstance(method, str):
        normalized = method.strip().lower()

        try:
            return _METHOD_NAMES[normalized]
        except KeyError as error:
            raise UnsupportedECCError(
                f"Unsupported ECC method: {method!r}."
            ) from error

    try:
        return ErrorCorrectionMethod(method)
    except (TypeError, ValueError) as error:
        raise UnsupportedECCError(
            f"Unsupported ECC method: {method!r}."
        ) from error


def validate_repetition_copies(copies: int) -> None:
    """
    Validate a repetition-code copy count.

    An odd count is required so every group always has a possible majority.
    """
    if isinstance(copies, bool) or not isinstance(copies, int):
        raise ECCValidationError("copies must be an integer.")

    if copies < 3:
        raise ECCValidationError("copies must be at least 3.")

    if copies > 255:
        raise ECCValidationError("copies cannot exceed 255.")

    if copies % 2 == 0:
        raise ECCValidationError("copies must be an odd number.")


def _encode_repetition(data: bytes, copies: int) -> bytes:
    validate_repetition_copies(copies)

    encoded = bytearray(len(data) * copies)
    destination_index = 0

    for byte_value in data:
        encoded[destination_index:destination_index + copies] = bytes(
            [byte_value]
        ) * copies
        destination_index += copies

    return bytes(encoded)


def _decode_repetition(
    data: bytes,
    copies: int,
) -> tuple[bytes, int]:
    validate_repetition_copies(copies)

    if len(data) % copies != 0:
        raise ECCValidationError(
            "Repetition-encoded payload size must be divisible by copies."
        )

    decoded = bytearray(len(data) // copies)
    corrected_symbols = 0
    required_majority = (copies // 2) + 1

    for output_index in range(len(decoded)):
        start = output_index * copies
        group = data[start:start + copies]

        counts: dict[int, int] = {}
        for byte_value in group:
            counts[byte_value] = counts.get(byte_value, 0) + 1

        majority_value, majority_count = max(
            counts.items(),
            key=lambda item: item[1],
        )

        if majority_count < required_majority:
            raise UncorrectableECCError(
                f"No majority exists for repetition block {output_index}."
            )

        decoded[output_index] = majority_value

        if any(byte_value != majority_value for byte_value in group):
            corrected_symbols += 1

    return bytes(decoded), corrected_symbols


def encode(
    data: BytesLike,
    method: ErrorCorrectionMethod | str | int = ErrorCorrectionMethod.NONE,
    *,
    repetition_copies: int = 3,
) -> ECCEncodeResult:
    """
    Apply an ECC method to bytes before DNA encoding.

    Store the returned `method` in the DSB header and `parameters` in its
    metadata so the decoder can reconstruct the original payload.
    """
    raw_data = _as_bytes(data)
    normalized_method = normalize_method(method)

    if normalized_method == ErrorCorrectionMethod.NONE:
        return ECCEncodeResult(
            data=raw_data,
            method=normalized_method,
            original_size=len(raw_data),
            parameters={},
        )

    if normalized_method == ErrorCorrectionMethod.REPETITION:
        return ECCEncodeResult(
            data=_encode_repetition(raw_data, repetition_copies),
            method=normalized_method,
            original_size=len(raw_data),
            parameters={"copies": repetition_copies},
        )

    if normalized_method == ErrorCorrectionMethod.REED_SOLOMON:
        raise UnsupportedECCError(
            "Reed-Solomon ECC is reserved for a later version of the engine."
        )

    raise UnsupportedECCError(
        f"Unsupported ECC method code: {int(normalized_method)}."
    )


def decode(
    data: BytesLike,
    method: ErrorCorrectionMethod | str | int = ErrorCorrectionMethod.NONE,
    *,
    repetition_copies: int = 3,
    expected_size: int | None = None,
) -> ECCDecodeResult:
    """
    Decode ECC-protected bytes and recover correctable errors.

    `expected_size` is optional but recommended. It confirms that decoding
    produced the compressed payload size expected by the container metadata.
    """
    encoded_data = _as_bytes(data)
    normalized_method = normalize_method(method)

    if expected_size is not None:
        if isinstance(expected_size, bool) or not isinstance(expected_size, int):
            raise ECCValidationError("expected_size must be an integer or None.")

        if expected_size < 0:
            raise ECCValidationError("expected_size cannot be negative.")

    if normalized_method == ErrorCorrectionMethod.NONE:
        result = ECCDecodeResult(
            data=encoded_data,
            method=normalized_method,
            corrected_symbols=0,
            parameters={},
        )
    elif normalized_method == ErrorCorrectionMethod.REPETITION:
        decoded_data, corrected_symbols = _decode_repetition(
            encoded_data,
            repetition_copies,
        )
        result = ECCDecodeResult(
            data=decoded_data,
            method=normalized_method,
            corrected_symbols=corrected_symbols,
            parameters={"copies": repetition_copies},
        )
    elif normalized_method == ErrorCorrectionMethod.REED_SOLOMON:
        raise UnsupportedECCError(
            "Reed-Solomon ECC is reserved for a later version of the engine."
        )
    else:
        raise UnsupportedECCError(
            f"Unsupported ECC method code: {int(normalized_method)}."
        )

    if expected_size is not None and len(result.data) != expected_size:
        raise ECCValidationError(
            f"Decoded payload size mismatch: expected {expected_size} bytes, "
            f"received {len(result.data)} bytes."
        )

    return result


def _self_test() -> None:
    original_data = b"DNA Storage Brain"

    encoded_result = encode(
        original_data,
        ErrorCorrectionMethod.REPETITION,
        repetition_copies=3,
    )

    assert encoded_result.stored_size == len(original_data) * 3
    assert encoded_result.redundancy_bytes == len(original_data) * 2

    damaged_data = bytearray(encoded_result.data)
    damaged_data[0] = ord("X")
    damaged_data[3] = ord("Y")

    decoded_result = decode(
        damaged_data,
        ErrorCorrectionMethod.REPETITION,
        repetition_copies=3,
        expected_size=len(original_data),
    )

    assert decoded_result.data == original_data
    assert decoded_result.corrected_symbols == 2

    passthrough_result = encode(original_data, ErrorCorrectionMethod.NONE)
    assert passthrough_result.data == original_data

    print("ECC self-test passed.")


if __name__ == "__main__":
    _self_test()