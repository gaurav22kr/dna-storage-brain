"""
Integration tests for storing and retrieving JPEG-style binary files.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from brain.brain import DNAStorageBrain, StorageOptions


class JpegFileStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.brain = DNAStorageBrain()
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_jpeg_binary_round_trip(self) -> None:
        original_path = self.directory / "photo.jpg"
        dna_path = self.directory / "photo.dna"
        recovered_path = self.directory / "recovered_photo.jpg"

        jpeg_like_data = (
            b"\xFF\xD8\xFF\xE0"
            b"\x00\x10"
            b"JFIF\x00"
            b"\x01\x02\x00\x00\x01\x00\x01\x00\x00"
            b"\xFF\xDB"
            b"\x00\x43"
            + bytes(range(64))
            + b"\xFF\xC0"
            + b"\x00\x11\x08\x00\x10\x00\x10\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01"
            + b"\xFF\xDA"
            + b"\x00\x0C\x03\x01\x00\x02\x11\x03\x11\x00\x3F\x00"
            + bytes(range(256)) * 20
            + b"\xFF\xD9"
        )

        original_path.write_bytes(jpeg_like_data)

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
        self.assertEqual(recovered_path.read_bytes(), jpeg_like_data)
        self.assertEqual(retrieval_result.data, jpeg_like_data)
        self.assertEqual(storage_result.file_metadata.filename, "photo.jpg")
        self.assertEqual(storage_result.file_metadata.extension, ".jpg")
        self.assertEqual(storage_result.file_metadata.media_type, "image/jpeg")
        self.assertEqual(
            storage_result.container.header.original_size,
            len(jpeg_like_data),
        )

    def test_jpeg_data_with_all_byte_values_round_trips(self) -> None:
        original_path = self.directory / "binary_photo.jpg"
        dna_path = self.directory / "binary_photo.dna"
        recovered_path = self.directory / "recovered_binary_photo.jpg"

        image_data = (
            b"\xFF\xD8\xFF"
            + bytes(range(256)) * 16
            + b"\x00\xFF\x00\xFF"
            + b"\xFF\xD9"
        )

        original_path.write_bytes(image_data)

        self.brain.store_file(
            original_path,
            dna_path,
            options=StorageOptions(
                compression="zlib",
                ecc="repetition",
                repetition_copies=3,
            ),
        )

        result = self.brain.retrieve_file(dna_path, recovered_path)

        self.assertEqual(recovered_path.read_bytes(), image_data)
        self.assertEqual(result.data, image_data)
        self.assertEqual(result.file_metadata.media_type, "image/jpeg")


if __name__ == "__main__":
    unittest.main()