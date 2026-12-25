"""
Binary-to-DNA encoder for DNA Storage Brain v1.0.

Each pair of bits maps directly to one DNA base:

    00 -> A
    01 -> C
    10 -> G
    11 -> T

This direct mapping is binary-safe, deterministic, and reversible.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Union


BytesLike = Union[bytes, bytearray, memoryview]

DNA_BASES = "ACGT"
BITS_TO_BASE = {
    0b00: "A",
    0b01: "C",
    0b10: "G",
    0b11: "T",
}

_BYTE_TO_DNA = tuple(
    "".join(
        BITS_TO_BASE[(byte_value >> shift) & 0b11]
        for shift in (6, 4, 2, 0)
    )
    for byte_value in range(256)
)


class DNAEncodingError(Exception):
    """Base exception for DNA encoding errors."""


class DNASequenceValidationError(DNAEncodingError):
    """Raised when a DNA sequence contains invalid bases."""


@dataclass(frozen=True)
class DNAEncodingResult:
    """The result of converting binary data into a DNA sequence."""

    sequence: str
    input_size: int
    input_bit_length: int
    padding_bits: int

    @property
    def base_count(self) -> int:
        """Number of DNA bases in the encoded sequence."""
        return len(self.sequence)

    @property
    def encoded_bit_length(self) -> int:
        """Number of represented bits, including any final padding bits."""
        return self.base_count * 2


def _as_bytes(data: BytesLike) -> bytes:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("data must be bytes-like.")

    return bytes(data)


def validate_sequence(sequence: str) -> str:
    """
    Validate and normalize a DNA sequence.

    Whitespace is ignored, allowing sequences to be read from wrapped .dna files.
    Returned sequences always use uppercase A, C, G, and T.
    """
    if not isinstance(sequence, str):
        raise TypeError("sequence must be a string.")

    normalized = "".join(sequence.split()).upper()
    invalid_bases = sorted(set(normalized) - set(DNA_BASES))

    if invalid_bases:
        raise DNASequenceValidationError(
            "DNA sequence contains invalid bases: "
            + ", ".join(repr(base) for base in invalid_bases)
        )

    return normalized


def encode(data: BytesLike) -> DNAEncodingResult:
    """
    Encode complete bytes into DNA.

    Because every byte contains four two-bit pairs, byte-based encoding never
    requires padding.
    """
    raw_data = _as_bytes(data)
    sequence = "".join(_BYTE_TO_DNA[byte_value] for byte_value in raw_data)

    return DNAEncodingResult(
        sequence=sequence,
        input_size=len(raw_data),
        input_bit_length=len(raw_data) * 8,
        padding_bits=0,
    )


def encode_bits(data: BytesLike, bit_length: int) -> DNAEncodingResult:
    """
    Encode only the first `bit_length` most-significant bits from data.

    This is useful for future bit-level formats. For normal DSB containers,
    use `encode()`, which always has zero padding bits.
    """
    raw_data = _as_bytes(data)

    if isinstance(bit_length, bool) or not isinstance(bit_length, int):
        raise TypeError("bit_length must be an integer.")

    available_bits = len(raw_data) * 8

    if not 0 <= bit_length <= available_bits:
        raise ValueError(
            f"bit_length must be between 0 and {available_bits}, "
            f"received {bit_length}."
        )

    if bit_length == available_bits:
        return encode(raw_data)

    padding_bits = (-bit_length) % 2
    output_bases: list[str] = []
    current_pair = 0
    bits_in_pair = 0

    for bit_index in range(bit_length):
        byte_index = bit_index // 8
        bit_offset = 7 - (bit_index % 8)
        bit_value = (raw_data[byte_index] >> bit_offset) & 0b1

        current_pair = (current_pair << 1) | bit_value
        bits_in_pair += 1

        if bits_in_pair == 2:
            output_bases.append(BITS_TO_BASE[current_pair])
            current_pair = 0
            bits_in_pair = 0

    if bits_in_pair:
        current_pair <<= 2 - bits_in_pair
        output_bases.append(BITS_TO_BASE[current_pair])

    return DNAEncodingResult(
        sequence="".join(output_bases),
        input_size=len(raw_data),
        input_bit_length=bit_length,
        padding_bits=padding_bits,
    )


def format_sequence(sequence: str, *, line_width: int = 80) -> str:
    """
    Return a normalized DNA sequence wrapped into fixed-width text lines.

    The returned text always ends with one newline.
    """
    normalized_sequence = validate_sequence(sequence)

    if isinstance(line_width, bool) or not isinstance(line_width, int):
        raise TypeError("line_width must be an integer.")

    if line_width <= 0:
        raise ValueError("line_width must be greater than zero.")

    if not normalized_sequence:
        return "\n"

    lines = [
        normalized_sequence[index:index + line_width]
        for index in range(0, len(normalized_sequence), line_width)
    ]
    return "\n".join(lines) + "\n"


def write_sequence(
    sequence: str,
    path: str | Path,
    *,
    line_width: int = 80,
) -> None:
    """Write a wrapped DNA sequence to a UTF-8 .dna text file."""
    Path(path).write_text(
        format_sequence(sequence, line_width=line_width),
        encoding="utf-8",
    )


def _self_test() -> None:
    result = encode(bytes([0b00011011]))

    assert result.sequence == "ACGT"
    assert result.padding_bits == 0
    assert result.input_bit_length == 8
    assert result.encoded_bit_length == 8

    partial_result = encode_bits(bytes([0b01000000]), 3)

    assert partial_result.sequence == "CA"
    assert partial_result.padding_bits == 1
    assert partial_result.input_bit_length == 3

    assert validate_sequence(" acgt\nACGT ") == "ACGTACGT"
    assert format_sequence("ACGTAC", line_width=4) == "ACGT\nAC\n"

    try:
        validate_sequence("ACGTX")
    except DNASequenceValidationError:
        pass
    else:
        raise AssertionError("Invalid DNA base was not detected.")

    print("Encoder self-test passed.")


if __name__ == "__main__":
    _self_test()