"""
Integration tests for storing and retrieving PDF-style binary files.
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


class PdfFileStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.brain = DNAStorageBrain()
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_pdf_binary_round_trip(self) -> None:
        original_path = self.directory / "report.pdf"
        dna_path = self.directory / "report.dna"
        recovered_path = self.directory / "recovered_report.pdf"

        pdf_data = (
            b"%PDF-1.7\n"
            b"%\xe2\xe3\xcf\xd3\n"
            b"1 0 obj\n"
            b"<< /Type /Catalog /Pages 2 0 R >>\n"
            b"endobj\n"
            b"2 0 obj\n"
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>\n"
            b"endobj\n"
            b"3 0 obj\n"
            b"<< /Type /Page /Parent 2 0 R "
            b"/MediaBox [0 0 612 792] /Contents 4 0 R >>\n"
            b"endobj\n"
            b"4 0 obj\n"
            b"<< /Length 44 >>\n"
            b"stream\n"
            b"BT /F1 18 Tf 72 720 Td (DNA Storage Brain) Tj ET\n"
            b"endstream\n"
            b"endobj\n"
            b"xref\n"
            b"0 5\n"
            b"0000000000 65535 f \n"
            b"0000000015 00000 n \n"
            b"0000000064 00000 n \n"
            b"0000000121 00000 n \n"
            b"0000000210 00000 n \n"
            b"trailer\n"
            b"<< /Size 5 /Root 1 0 R >>\n"
            b"startxref\n"
            b"320\n"
            b"%%EOF\n"
            + bytes(range(256)) * 10
        )

        original_path.write_bytes(pdf_data)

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
        self.assertEqual(recovered_path.read_bytes(), pdf_data)
        self.assertEqual(retrieval_result.data, pdf_data)
        self.assertEqual(storage_result.file_metadata.filename, "report.pdf")
        self.assertEqual(storage_result.file_metadata.extension, ".pdf")
        self.assertEqual(
            storage_result.file_metadata.media_type,
            "application/pdf",
        )
        self.assertEqual(
            storage_result.container.header.original_size,
            len(pdf_data),
        )

    def test_pdf_round_trip_with_repetition_ecc(self) -> None:
        original_path = self.directory / "protected_report.pdf"
        dna_path = self.directory / "protected_report.dna"
        recovered_path = self.directory / "recovered_protected_report.pdf"

        pdf_data = (
            b"%PDF-1.4\n"
            + b"0 1 2 3 4 5 6 7 8 9\n" * 1_000
            + b"%%EOF\n"
        )
        original_path.write_bytes(pdf_data)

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

        self.assertEqual(recovered_path.read_bytes(), pdf_data)
        self.assertEqual(retrieval_result.data, pdf_data)
        self.assertEqual(storage_result.ecc.method.name, "REPETITION")
        self.assertEqual(retrieval_result.ecc.corrected_symbols, 0)


if __name__ == "__main__":
    unittest.main()