"""
DNA-to-binary decoder for DNA Storage Brain v1.0.

This reverses the direct two-bit DNA mapping used by encoder.py:

    A -> 00
    C -> 01
    G -> 10
    T -> 11
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

try:
    from .encoder import DNASequenceValidationError, validate_sequence
except ImportError:
    from encoder import DNASequenceValidationError, validate_sequence


BASE_TO_BITS = {
    "A": 0b00,
    "C": 0b01,
    "G": 0b10,
    "T": 0b11,
}


class DNADecodingError(Exception):
    """Base exception for DNA decoding errors."""


class DNAPaddingError(DNADecodingError):
    """Raised when DNA padding metadata is invalid."""


@dataclass(frozen=True)
class DNADecodingResult:
    """The result of converting a DNA sequence back into binary data."""

    data: bytes
    sequence_length: int
    decoded_bit_length: int
    padding_bits: int

    @property
    def byte_count(self) -> int:
        """Number of bytes returned in `data`."""
        return len(self.data)


def _validate_padding(sequence_length: int, padding_bits: int) -> None:
    if isinstance(padding_bits, bool) or not isinstance(padding_bits, int):
        raise TypeError("padding_bits must be an integer.")

    if not 0 <= padding_bits <= 7:
        raise DNAPaddingError("padding_bits must be between 0 and 7.")

    encoded_bit_length = sequence_length * 2

    if padding_bits > encoded_bit_length:
        raise DNAPaddingError(
            "padding_bits cannot exceed the number of encoded bits."
        )


def decode(
    sequence: str,
    *,
    padding_bits: int = 0,
    expected_size: int | None = None,
) -> DNADecodingResult:
    """
    Decode a DNA sequence into binary-safe bytes.

    Whitespace in `sequence` is ignored. `padding_bits` must match the value
    recorded by the encoder or DSB container header.

    If meaningful bits do not fill the final byte, the remaining low-order bits
    of the returned final byte are zero. `decoded_bit_length` records how many
    bits are meaningful.
    """
    try:
        normalized_sequence = validate_sequence(sequence)
    except DNASequenceValidationError as error:
        raise DNADecodingError(str(error)) from error

    _validate_padding(len(normalized_sequence), padding_bits)

    if expected_size is not None:
        if isinstance(expected_size, bool) or not isinstance(expected_size, int):
            raise TypeError("expected_size must be an integer or None.")

        if expected_size < 0:
            raise ValueError("expected_size cannot be negative.")

    encoded_bit_length = len(normalized_sequence) * 2
    decoded_bit_length = encoded_bit_length - padding_bits

    if padding_bits:
        final_base_value = BASE_TO_BITS[normalized_sequence[-1]]
        padding_mask = (1 << padding_bits) - 1

        if final_base_value & padding_mask:
            raise DNAPaddingError(
                "DNA sequence has non-zero bits where zero padding is expected."
            )

    output = bytearray()
    current_byte = 0
    bits_in_current_byte = 0
    meaningful_bits_processed = 0

    for base in normalized_sequence:
        base_value = BASE_TO_BITS[base]

        for shift in (1, 0):
            if meaningful_bits_processed >= decoded_bit_length:
                break

            bit_value = (base_value >> shift) & 0b1
            current_byte = (current_byte << 1) | bit_value
            bits_in_current_byte += 1
            meaningful_bits_processed += 1

            if bits_in_current_byte == 8:
                output.append(current_byte)
                current_byte = 0
                bits_in_current_byte = 0

    if bits_in_current_byte:
        current_byte <<= 8 - bits_in_current_byte
        output.append(current_byte)

    result = DNADecodingResult(
        data=bytes(output),
        sequence_length=len(normalized_sequence),
        decoded_bit_length=decoded_bit_length,
        padding_bits=padding_bits,
    )

    if expected_size is not None and result.byte_count != expected_size:
        raise DNADecodingError(
            f"Decoded byte count mismatch: expected {expected_size}, "
            f"received {result.byte_count}."
        )

    return result


def read_sequence(path: str | Path) -> str:
    """Read and validate a DNA sequence from a UTF-8 .dna text file."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as error:
        raise DNADecodingError(f"Unable to read DNA sequence file: {path}") from error

    try:
        return validate_sequence(text)
    except DNASequenceValidationError as error:
        raise DNADecodingError(
            f"DNA sequence file contains invalid bases: {path}"
        ) from error


def decode_file(
    path: str | Path,
    *,
    padding_bits: int = 0,
    expected_size: int | None = None,
) -> DNADecodingResult:
    """Read a .dna file and decode it into binary bytes."""
    return decode(
        read_sequence(path),
        padding_bits=padding_bits,
        expected_size=expected_size,
    )


def _self_test() -> None:
    decoded = decode("ACGT")

    assert decoded.data == bytes([0b00011011])
    assert decoded.padding_bits == 0
    assert decoded.decoded_bit_length == 8

    partial_decoded = decode("CA", padding_bits=1)

    assert partial_decoded.data == bytes([0b01000000])
    assert partial_decoded.decoded_bit_length == 3

    try:
        decode("ACGX")
    except DNADecodingError:
        pass
    else:
        raise AssertionError("Invalid DNA sequence was not detected.")

    try:
        decode("AC", padding_bits=1)
    except DNAPaddingError:
        pass
    else:
        raise AssertionError("Non-zero padding was not detected.")

    print("Decoder self-test passed.")


if __name__ == "__main__":
    _self_test()