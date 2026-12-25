"""
Integration tests for storing and retrieving MP4-style binary files.
"""

from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from brain.brain import DNAStorageBrain, StorageOptions


def _mp4_box(box_type: bytes, payload: bytes) -> bytes:
    """Build a simple ISO Base Media File Format box."""
    return struct.pack(">I4s", len(payload) + 8, box_type) + payload


class Mp4FileStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.brain = DNAStorageBrain()
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_mp4_binary_round_trip(self) -> None:
        original_path = self.directory / "video.mp4"
        dna_path = self.directory / "video.dna"
        recovered_path = self.directory / "recovered_video.mp4"

        file_type_box = _mp4_box(
            b"ftyp",
            b"isom\x00\x00\x02\x00isomiso2avc1mp41",
        )
        metadata_box = _mp4_box(
            b"free",
            b"DNA Storage Brain MP4 integration test",
        )
        media_payload = bytes(
            (index * 37 + 11) % 256
            for index in range(50_000)
        )
        media_box = _mp4_box(b"mdat", media_payload)

        mp4_data = file_type_box + metadata_box + media_box
        original_path.write_bytes(mp4_data)

        storage_result = self.brain.store_file(
            original_path,
            dna_path,
            options=StorageOptions(
                compression="auto",
                ecc="none",
            ),
        )

        retrieval_result = self.brain.retrieve_file(
            dna_path,
            recovered_path,
        )

        self.assertTrue(dna_path.exists())
        self.assertEqual(recovered_path.read_bytes(), mp4_data)
        self.assertEqual(retrieval_result.data, mp4_data)
        self.assertEqual(storage_result.file_metadata.filename, "video.mp4")
        self.assertEqual(storage_result.file_metadata.extension, ".mp4")
        self.assertEqual(storage_result.file_metadata.media_type, "video/mp4")
        self.assertEqual(
            storage_result.container.header.original_size,
            len(mp4_data),
        )

    def test_mp4_round_trip_without_compression(self) -> None:
        original_path = self.directory / "uncompressed_video.mp4"
        dna_path = self.directory / "uncompressed_video.dna"
        recovered_path = self.directory / "recovered_uncompressed_video.mp4"

        mp4_data = (
            _mp4_box(b"ftyp", b"mp42\x00\x00\x00\x00mp42isom")
            + _mp4_box(b"mdat", bytes(range(256)) * 30)
        )
        original_path.write_bytes(mp4_data)

        storage_result = self.brain.store_file(
            original_path,
            dna_path,
            options=StorageOptions(
                compression="none",
                ecc="none",
            ),
        )

        retrieval_result = self.brain.retrieve_file(
            dna_path,
            recovered_path,
        )

        self.assertEqual(recovered_path.read_bytes(), mp4_data)
        self.assertEqual(retrieval_result.data, mp4_data)
        self.assertEqual(
            storage_result.compression.method.name,
            "NONE",
        )
        self.assertEqual(
            retrieval_result.container.header.original_size,
            len(mp4_data),
        )


if __name__ == "__main__":
    unittest.main()