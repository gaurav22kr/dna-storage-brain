
# DNA Storage Brain v1.0

DNA Storage Brain converts any binary file into a DNA sequence using the four DNA bases:

```text
A, C, G, T
```

It supports binary-safe storage for text files, images, PDFs, videos, and other file types.

## Requirements

- Python 3.10 or newer
- No external Python packages

## Project Structure

```text
DNA-Storage-Brain/
├── README.md
├── requirements.txt
├── main.py
├── brain/
│   ├── __init__.py
│   ├── brain.py
│   ├── checksum.py
│   ├── compressor.py
│   ├── container.py
│   ├── decoder.py
│   ├── decompressor.py
│   ├── ecc.py
│   ├── encoder.py
│   ├── metadata.py
│   └── simulator.py
└── tests/
    ├── test_txt.py
    ├── test_jpg.py
    ├── test_mp4.py
    └── test_pdf.py
```

## Storage Pipeline

```text
Original File
    ↓
Compression
    ↓
Error-Correction Encoding
    ↓
DSB1 Binary Container
    ↓
DNA Encoding
    ↓
.dna File
```

Retrieval performs the same process in reverse:

```text
.dna File
    ↓
DNA Decoding
    ↓
DSB1 Container Validation
    ↓
Error-Correction Decoding
    ↓
Decompression
    ↓
Recovered Original File
```

## DSB1 Container

Every DNA sequence contains a serialized DSB1 binary container.

```text
[Header][Stored Payload][Footer]
```

The header records:

- Magic number: `DSB1`
- Format version
- Compression method
- Error-correction method
- Original file size
- Stored payload size
- DNA padding bits
- File metadata
- Checksum algorithm

The footer stores CRC32 checksums for both the header and stored payload.

## DNA Encoding

Binary data is converted using this direct two-bit mapping:

```text
00 → A
01 → C
10 → G
11 → T
```

Each input byte becomes four DNA bases.

Example:

```text
Binary byte: 00011011
DNA bases:  ACGT
```

## Commands

Store a file as DNA:

```bash
python3 main.py store example.txt
```

This creates:

```text
example.dna
```

Store with a selected compression method:

```bash
python3 main.py store video.mp4 --compression zlib
```

Available compression methods:

```text
auto
none
zlib
gzip
lzma
```

Store using repetition-based ECC:

```bash
python3 main.py store report.pdf --ecc repetition --copies 3
```

Retrieve the original file:

```bash
python3 main.py retrieve example.dna
```

By default, this creates:

```text
recovered_example.txt
```

Choose an output path:

```bash
python3 main.py retrieve example.dna --output restored.txt
```

Inspect and validate a DNA file:

```bash
python3 main.py inspect example.dna
```

Overwrite an existing output file:

```bash
python3 main.py store example.txt --force
```

## Testing

Run the complete test suite from the project root:

```bash
python3 -m unittest discover -s tests -v
```

Run one test file:

```bash
python3 -m unittest tests.test_txt -v
```

Run a module self-test:

```bash
python3 brain/container.py
python3 brain/compressor.py
python3 brain/decompressor.py
python3 brain/ecc.py
python3 brain/encoder.py
python3 brain/decoder.py
python3 brain/metadata.py
python3 brain/simulator.py
python3 brain/brain.py
```

## Current Test Coverage

The included integration tests verify lossless storage and retrieval of:

```text
Text files
JPEG-style binary files
MP4-style binary files
PDF-style binary files
```

They also verify:

```text
Binary-safe storage
Compression
Repetition ECC round trips
DNA output validation
File metadata preservation
Container integrity validation
```

## Important Current Limitation

The current DSB1 container validates its payload checksum before the ECC decoder runs.

This means that a mutated or corrupted DNA sequence will currently fail container validation before repetition ECC can attempt correction. Repetition ECC is stored and decoded correctly for normal round trips, but full recovery from damaged DNA sequences requires a future recovery-mode container parser.

## Research Features

The project already includes `simulator.py`, which can simulate:

```text
Substitutions
Insertions
Deletions
GC-content measurements
Homopolymer measurements
```

Future improvements may include:

```text
Reed-Solomon ECC
Mutation-tolerant container recovery
GC-content optimization
Homopolymer avoidance
DNA synthesis constraints
DNA sequencing support
Cloud storage API
```
```