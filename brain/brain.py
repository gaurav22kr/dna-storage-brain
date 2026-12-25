"""
DNA Storage Brain v1.0 pipeline.

Storage flow:

    Original bytes
        -> Compression
        -> Error-correction encoding
        -> DSB1 container
        -> DNA sequence

Retrieval reverses the same process.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Union

try:
    from .compressor import CompressionResult, compress
    from .container import DSBContainer, ErrorCorrectionMethod
    from .decoder import DNADecodingResult, decode, read_sequence
    from .decompressor import DecompressionResult, decompress
    from .ecc import ECCDecodeResult, ECCEncodeResult, decode as ecc_decode
    from .ecc import encode as ecc_encode
    from .encoder import DNAEncodingResult, encode, write_sequence
    from .metadata import FileMetadata, MetadataValidationError
except ImportError:
    from compressor import CompressionResult, compress
    from container import DSBContainer, ErrorCorrectionMethod
    from decoder import DNADecodingResult, decode, read_sequence
    from decompressor import DecompressionResult, decompress
    from ecc import ECCDecodeResult, ECCEncodeResult, decode as ecc_decode
    from ecc import encode as ecc_encode
    from encoder import DNAEncodingResult, encode, write_sequence
    from metadata import FileMetadata, MetadataValidationError


BytesLike = Union[bytes, bytearray, memoryview]

_PIPELINE_METADATA_KEY = "dsb_pipeline"
_PIPELINE_VERSION = 1


class BrainError(Exception):
    """Base exception for DNA Storage Brain pipeline errors."""


class PipelineMetadataError(BrainError):
    """Raised when DSB pipeline metadata is missing or invalid."""


@dataclass(frozen=True)
class StorageOptions:
    """Configuration for one DNA storage operation."""

    compression: str | int = "auto"
    compression_level: int | None = None
    ecc: str | int = ErrorCorrectionMethod.NONE
    repetition_copies: int = 3
    dna_line_width: int = 80


@dataclass(frozen=True)
class StorageResult:
    """Artifacts and measurements produced by one storage operation."""

    container: DSBContainer
    dna: DNAEncodingResult
    compression: CompressionResult
    ecc: ECCEncodeResult
    file_metadata: FileMetadata

    @property
    def dna_sequence(self) -> str:
        """The final DNA sequence ready to save as a .dna file."""
        return self.dna.sequence

    @property
    def container_size(self) -> int:
        """Serialized DSB container size in bytes."""
        return len(self.container.to_bytes())


@dataclass(frozen=True)
class RetrievalResult:
    """Artifacts and measurements produced by one retrieval operation."""

    data: bytes
    container: DSBContainer
    dna: DNADecodingResult
    ecc: ECCDecodeResult
    decompression: DecompressionResult
    file_metadata: FileMetadata


def _as_bytes(data: BytesLike) -> bytes:
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise TypeError("data must be bytes-like.")

    return bytes(data)


def _build_container_metadata(
    file_metadata: FileMetadata,
    compression_result: CompressionResult,
    ecc_result: ECCEncodeResult,
) -> dict[str, Any]:
    metadata = file_metadata.to_dict()

    metadata[_PIPELINE_METADATA_KEY] = {
        "version": _PIPELINE_VERSION,
        "compression_method": compression_result.method.name.lower(),
        "compressed_size": compression_result.stored_size,
        "ecc_method": ecc_result.method.name.lower(),
        "ecc_parameters": dict(ecc_result.parameters),
    }

    return metadata


def _read_pipeline_metadata(
    metadata: Mapping[str, Any],
) -> tuple[int, Mapping[str, Any]]:
    pipeline_metadata = metadata.get(_PIPELINE_METADATA_KEY)

    if not isinstance(pipeline_metadata, Mapping):
        raise PipelineMetadataError(
            f"Container metadata is missing {_PIPELINE_METADATA_KEY!r}."
        )

    version = pipeline_metadata.get("version")

    if version != _PIPELINE_VERSION:
        raise PipelineMetadataError(
            f"Unsupported pipeline metadata version: {version!r}."
        )

    compressed_size = pipeline_metadata.get("compressed_size")

    if (
        isinstance(compressed_size, bool)
        or not isinstance(compressed_size, int)
        or compressed_size < 0
    ):
        raise PipelineMetadataError(
            "Pipeline metadata contains an invalid compressed_size."
        )

    ecc_parameters = pipeline_metadata.get("ecc_parameters", {})

    if not isinstance(ecc_parameters, Mapping):
        raise PipelineMetadataError(
            "Pipeline metadata contains invalid ECC parameters."
        )

    return compressed_size, ecc_parameters


class DNAStorageBrain:
    """High-level API for storing and retrieving files as DNA sequences."""

    def store_bytes(
        self,
        data: BytesLike,
        *,
        metadata: FileMetadata | None = None,
        options: StorageOptions | None = None,
    ) -> StorageResult:
        """
        Convert bytes into a validated DSB1 container and DNA sequence.

        If no metadata is supplied, safe generic metadata is created.
        """
        original_data = _as_bytes(data)
        storage_options = options or StorageOptions()

        file_metadata = metadata or FileMetadata(
            filename="data.bin",
            original_size=len(original_data),
        )

        if file_metadata.original_size != len(original_data):
            raise BrainError(
                "metadata.original_size must match the supplied data length."
            )

        compression_result = compress(
            original_data,
            storage_options.compression,
            level=storage_options.compression_level,
        )

        ecc_result = ecc_encode(
            compression_result.data,
            storage_options.ecc,
            repetition_copies=storage_options.repetition_copies,
        )

        container = DSBContainer.create(
            ecc_result.data,
            original_size=len(original_data),
            compression=compression_result.method,
            ecc=ecc_result.method,
            padding_bits=0,
            metadata=_build_container_metadata(
                file_metadata,
                compression_result,
                ecc_result,
            ),
        )

        dna_result = encode(container.to_bytes())

        return StorageResult(
            container=container,
            dna=dna_result,
            compression=compression_result,
            ecc=ecc_result,
            file_metadata=file_metadata,
        )

    def store_file(
        self,
        input_path: str | Path,
        output_path: str | Path,
        *,
        options: StorageOptions | None = None,
    ) -> StorageResult:
        """
        Store an input file as a wrapped UTF-8 DNA sequence file.

        The output normally uses the `.dna` extension.
        """
        source_path = Path(input_path)

        try:
            original_data = source_path.read_bytes()
            file_metadata = FileMetadata.from_file(source_path)
        except (OSError, MetadataValidationError) as error:
            raise BrainError(f"Unable to prepare source file: {source_path}") from error

        result = self.store_bytes(
            original_data,
            metadata=file_metadata,
            options=options,
        )

        storage_options = options or StorageOptions()
        write_sequence(
            result.dna_sequence,
            output_path,
            line_width=storage_options.dna_line_width,
        )

        return result

    def retrieve_sequence(self, sequence: str) -> RetrievalResult:
        """
        Recover original bytes from a DNA sequence.

        The decoded sequence must contain one intact DSB1 container.
        """
        dna_result = decode(sequence)
        container = DSBContainer.from_bytes(dna_result.data)

        try:
            file_metadata = FileMetadata.from_dict(container.header.metadata)
        except MetadataValidationError as error:
            raise PipelineMetadataError(
                "Container file metadata is invalid."
            ) from error

        if file_metadata.original_size != container.header.original_size:
            raise PipelineMetadataError(
                "File metadata size does not match the DSB container header."
            )

        compressed_size, ecc_parameters = _read_pipeline_metadata(
            container.header.metadata
        )

        repetition_copies = ecc_parameters.get("copies", 3)

        ecc_result = ecc_decode(
            container.payload,
            container.header.ecc,
            repetition_copies=repetition_copies,
            expected_size=compressed_size,
        )

        decompression_result = decompress(
            ecc_result.data,
            container.header.compression,
            expected_size=container.header.original_size,
        )

        return RetrievalResult(
            data=decompression_result.data,
            container=container,
            dna=dna_result,
            ecc=ecc_result,
            decompression=decompression_result,
            file_metadata=file_metadata,
        )

    def retrieve_file(
        self,
        input_path: str | Path,
        output_path: str | Path,
    ) -> RetrievalResult:
        """Read a .dna file, recover its original bytes, and write them to disk."""
        sequence = read_sequence(input_path)
        result = self.retrieve_sequence(sequence)

        try:
            Path(output_path).write_bytes(result.data)
        except OSError as error:
            raise BrainError(
                f"Unable to write recovered file: {output_path}"
            ) from error

        return result


def _self_test() -> None:
    original_data = (
        b"DNA Storage Brain v1.0 is binary safe.\n"
        b"\x00\x01\x02\xff"
    ) * 500

    brain = DNAStorageBrain()

    storage_result = brain.store_bytes(
        original_data,
        metadata=FileMetadata(
            filename="example.bin",
            original_size=len(original_data),
            media_type="application/octet-stream",
            extension=".bin",
        ),
        options=StorageOptions(
            compression="auto",
            ecc="repetition",
            repetition_copies=3,
        ),
    )

    retrieval_result = brain.retrieve_sequence(storage_result.dna_sequence)

    assert retrieval_result.data == original_data
    assert retrieval_result.file_metadata.filename == "example.bin"
    assert retrieval_result.container.header.original_size == len(original_data)
    assert retrieval_result.ecc.corrected_symbols == 0

    print("DNA Storage Brain self-test passed.")


if __name__ == "__main__":
    _self_test()