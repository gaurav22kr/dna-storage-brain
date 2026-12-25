"""
Command-line interface for DNA Storage Brain v1.0.

Examples:

    python3 main.py store video.mp4
    python3 main.py retrieve video.dna
    python3 main.py inspect video.dna
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from brain.brain import BrainError, DNAStorageBrain, StorageOptions
from brain.compressor import CompressionError
from brain.container import ContainerError
from brain.decoder import DNADecodingError
from brain.decompressor import DecompressionError
from brain.ecc import ECCError
from brain.encoder import DNAEncodingError
from brain.metadata import MetadataError


EXPECTED_ERRORS = (
    BrainError,
    CompressionError,
    ContainerError,
    DNADecodingError,
    DecompressionError,
    ECCError,
    DNAEncodingError,
    MetadataError,
    OSError,
    ValueError,
    TypeError,
)


def _compression_level(value: str) -> int:
    level = int(value)

    if not 0 <= level <= 9:
        raise argparse.ArgumentTypeError(
            "Compression level must be between 0 and 9."
        )

    return level


def _line_width(value: str) -> int:
    width = int(value)

    if width <= 0:
        raise argparse.ArgumentTypeError("Line width must be greater than zero.")

    return width


def _default_dna_path(input_path: Path) -> Path:
    if input_path.suffix:
        return input_path.with_suffix(".dna")

    return input_path.with_name(f"{input_path.name}.dna")


def _default_recovered_path(input_path: Path, filename: str) -> Path:
    return input_path.with_name(f"recovered_{filename}")


def _ensure_output_path_is_available(path: Path, force: bool) -> None:
    if path.exists() and not force:
        raise BrainError(
            f"Output file already exists: {path}. Use --force to overwrite it."
        )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="DNA Storage Brain",
        description="Store binary files as DNA sequences and retrieve them later.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    store_parser = subparsers.add_parser(
        "store",
        help="Convert a file into a DNA sequence file.",
    )
    store_parser.add_argument("input", type=Path, help="Input file to store.")
    store_parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Output .dna file. Defaults to the input name with a .dna extension.",
    )
    store_parser.add_argument(
        "--compression",
        choices=("auto", "none", "zlib", "gzip", "lzma"),
        default="auto",
        help="Compression method. Default: auto.",
    )
    store_parser.add_argument(
        "--compression-level",
        type=_compression_level,
        help="Compression level from 0 to 9.",
    )
    store_parser.add_argument(
        "--ecc",
        choices=("none", "repetition"),
        default="none",
        help="Error-correction method. Default: none.",
    )
    store_parser.add_argument(
        "--copies",
        type=int,
        default=3,
        help="Odd repetition copy count when using --ecc repetition. Default: 3.",
    )
    store_parser.add_argument(
        "--line-width",
        type=_line_width,
        default=80,
        help="DNA bases per output line. Default: 80.",
    )
    store_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing output file.",
    )

    retrieve_parser = subparsers.add_parser(
        "retrieve",
        help="Recover the original file from a DNA sequence file.",
    )
    retrieve_parser.add_argument("input", type=Path, help="Input .dna file.")
    retrieve_parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Recovered output path. Defaults to recovered_<original filename>.",
    )
    retrieve_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing output file.",
    )

    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Validate a DNA sequence and show its stored metadata.",
    )
    inspect_parser.add_argument("input", type=Path, help="Input .dna file.")

    return parser


def _store_file(arguments: argparse.Namespace) -> int:
    input_path = arguments.input
    output_path = arguments.output or _default_dna_path(input_path)

    _ensure_output_path_is_available(output_path, arguments.force)

    options = StorageOptions(
        compression=arguments.compression,
        compression_level=arguments.compression_level,
        ecc=arguments.ecc,
        repetition_copies=arguments.copies,
        dna_line_width=arguments.line_width,
    )

    brain = DNAStorageBrain()
    result = brain.store_file(input_path, output_path, options=options)

    print(f"Stored: {input_path}")
    print(f"DNA file: {output_path}")
    print(f"Original size: {result.file_metadata.original_size} bytes")
    print(f"Container size: {result.container_size} bytes")
    print(f"DNA bases: {result.dna.base_count}")
    print(f"Compression: {result.compression.method.name.lower()}")
    print(f"ECC: {result.ecc.method.name.lower()}")

    return 0


def _retrieve_file(arguments: argparse.Namespace) -> int:
    brain = DNAStorageBrain()
    sequence = arguments.input.read_text(encoding="utf-8")
    result = brain.retrieve_sequence(sequence)

    output_path = arguments.output or _default_recovered_path(
        arguments.input,
        result.file_metadata.filename,
    )

    _ensure_output_path_is_available(output_path, arguments.force)
    output_path.write_bytes(result.data)

    print(f"Retrieved: {arguments.input}")
    print(f"Recovered file: {output_path}")
    print(f"Recovered size: {len(result.data)} bytes")
    print(f"Corrected ECC symbols: {result.ecc.corrected_symbols}")

    return 0


def _inspect_file(arguments: argparse.Namespace) -> int:
    brain = DNAStorageBrain()
    sequence = arguments.input.read_text(encoding="utf-8")
    result = brain.retrieve_sequence(sequence)
    header = result.container.header
    metadata = result.file_metadata

    print(f"DNA file: {arguments.input}")
    print("Container magic: DSB1")
    print(f"Container version: {header.version}")
    print(f"Original filename: {metadata.filename}")
    print(f"Original size: {header.original_size} bytes")
    print(f"Stored payload size: {header.stored_size} bytes")
    print(f"Media type: {metadata.media_type}")
    print(f"Compression: {header.compression.name.lower()}")
    print(f"ECC: {header.ecc.name.lower()}")
    print(f"Padding bits: {header.padding_bits}")
    print(f"DNA bases: {result.dna.sequence_length}")
    print("Integrity: verified")

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    arguments = parser.parse_args(argv)

    try:
        if arguments.command == "store":
            return _store_file(arguments)

        if arguments.command == "retrieve":
            return _retrieve_file(arguments)

        if arguments.command == "inspect":
            return _inspect_file(arguments)

        parser.error(f"Unknown command: {arguments.command}")
        return 2
    except EXPECTED_ERRORS as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())