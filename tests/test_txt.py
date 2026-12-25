"""
Integration tests for storing and retrieving text files with DNA Storage Brain.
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
from brain.decoder import read_sequence


class TextFileStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.brain = DNAStorageBrain()
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_text_file_round_trip(self) -> None:
        original_path = self.directory / "message.txt"
        dna_path = self.directory / "message.dna"
        recovered_path = self.directory / "recovered_message.txt"

        original_text = (
            "DNA Storage Brain v1.0\n"
            "This text contains Unicode: नमस्ते, 🧬, café.\n"
            "It also contains multiple lines.\n"
        ) * 100

        original_path.write_text(original_text, encoding="utf-8")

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
        self.assertTrue(recovered_path.exists())
        self.assertEqual(
            recovered_path.read_text(encoding="utf-8"),
            original_text,
        )
        self.assertEqual(
            retrieval_result.data,
            original_text.encode("utf-8"),
        )
        self.assertEqual(
            storage_result.file_metadata.filename,
            "message.txt",
        )
        self.assertEqual(
            retrieval_result.file_metadata.filename,
            "message.txt",
        )
        self.assertEqual(
            storage_result.container.header.original_size,
            len(original_text.encode("utf-8")),
        )

    def test_dna_output_contains_only_valid_bases(self) -> None:
        original_path = self.directory / "bases.txt"
        dna_path = self.directory / "bases.dna"

        original_path.write_text(
            "ACGT is the DNA alphabet.\n" * 200,
            encoding="utf-8",
        )

        self.brain.store_file(
            original_path,
            dna_path,
            options=StorageOptions(compression="zlib"),
        )

        sequence = read_sequence(dna_path)

        self.assertTrue(sequence)
        self.assertTrue(set(sequence).issubset({"A", "C", "G", "T"}))

    def test_repetition_ecc_text_round_trip(self) -> None:
        original_path = self.directory / "ecc_message.txt"
        dna_path = self.directory / "ecc_message.dna"
        recovered_path = self.directory / "ecc_recovered.txt"

        original_text = "Protected text payload.\n" * 500
        original_path.write_text(original_text, encoding="utf-8")

        storage_result = self.brain.store_file(
            original_path,
            dna_path,
            options=StorageOptions(
                compression="zlib",
                ecc="repetition",
                repetition_copies=3,
            ),
        )

        retrieval_result = self.brain.retrieve_file(
            dna_path,
            recovered_path,
        )

        self.assertEqual(
            recovered_path.read_text(encoding="utf-8"),
            original_text,
        )
        self.assertEqual(
            storage_result.ecc.method.name,
            "REPETITION",
        )
        self.assertEqual(
            retrieval_result.ecc.corrected_symbols,
            0,
        )


if __name__ == "__main__":
    unittest.main()