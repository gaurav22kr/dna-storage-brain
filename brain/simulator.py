"""
DNA mutation simulator for DNA Storage Brain.

This module is for research and testing. It introduces realistic DNA sequence
errors without changing the original stored .dna file.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

try:
    from .encoder import validate_sequence
except ImportError:
    from encoder import validate_sequence


DNA_BASES = "ACGT"


class SimulationError(Exception):
    """Base exception for DNA simulation errors."""


@dataclass(frozen=True)
class MutationRates:
    """
    Per-base probabilities for simulated DNA mutations.

    Rates are independent. For each source base, deletion is considered first,
    followed by substitution and then insertion.
    """

    substitution: float = 0.0
    insertion: float = 0.0
    deletion: float = 0.0

    def __post_init__(self) -> None:
        for name, rate in (
            ("substitution", self.substitution),
            ("insertion", self.insertion),
            ("deletion", self.deletion),
        ):
            if isinstance(rate, bool) or not isinstance(rate, (int, float)):
                raise SimulationError(f"{name} rate must be a number.")

            if not 0.0 <= rate <= 1.0:
                raise SimulationError(
                    f"{name} rate must be between 0.0 and 1.0."
                )


@dataclass(frozen=True)
class MutationResult:
    """The output of one simulated mutation run."""

    original_sequence: str
    mutated_sequence: str
    substitutions: int
    insertions: int
    deletions: int

    @property
    def original_length(self) -> int:
        """Number of bases before mutation."""
        return len(self.original_sequence)

    @property
    def mutated_length(self) -> int:
        """Number of bases after mutation."""
        return len(self.mutated_sequence)

    @property
    def total_mutations(self) -> int:
        """Total number of mutation events."""
        return self.substitutions + self.insertions + self.deletions

    @property
    def mutation_rate(self) -> float:
        """Observed mutation events divided by original sequence length."""
        if not self.original_sequence:
            return 0.0

        return self.total_mutations / len(self.original_sequence)


@dataclass(frozen=True)
class SequenceStatistics:
    """Basic measurements for a DNA sequence."""

    length: int
    gc_content: float
    longest_homopolymer: int


def _different_base(original_base: str, generator: random.Random) -> str:
    choices = tuple(base for base in DNA_BASES if base != original_base)
    return generator.choice(choices)


def mutate(
    sequence: str,
    *,
    rates: MutationRates | None = None,
    seed: int | None = None,
) -> MutationResult:
    """
    Return a mutated copy of a DNA sequence.

    Supplying a seed makes the simulation deterministic and repeatable.
    """
    original_sequence = validate_sequence(sequence)
    mutation_rates = rates or MutationRates()
    generator = random.Random(seed)

    output: list[str] = []
    substitutions = 0
    insertions = 0
    deletions = 0

    for original_base in original_sequence:
        if generator.random() < mutation_rates.deletion:
            deletions += 1
        else:
            resulting_base = original_base

            if generator.random() < mutation_rates.substitution:
                resulting_base = _different_base(original_base, generator)
                substitutions += 1

            output.append(resulting_base)

        if generator.random() < mutation_rates.insertion:
            output.append(generator.choice(DNA_BASES))
            insertions += 1

    return MutationResult(
        original_sequence=original_sequence,
        mutated_sequence="".join(output),
        substitutions=substitutions,
        insertions=insertions,
        deletions=deletions,
    )


def sequence_statistics(sequence: str) -> SequenceStatistics:
    """Calculate GC content and longest repeated-base run."""
    normalized_sequence = validate_sequence(sequence)

    if not normalized_sequence:
        return SequenceStatistics(
            length=0,
            gc_content=0.0,
            longest_homopolymer=0,
        )

    gc_count = sum(
        base in {"G", "C"}
        for base in normalized_sequence
    )

    longest_homopolymer = 1
    current_homopolymer = 1
    previous_base = normalized_sequence[0]

    for base in normalized_sequence[1:]:
        if base == previous_base:
            current_homopolymer += 1
            longest_homopolymer = max(
                longest_homopolymer,
                current_homopolymer,
            )
        else:
            current_homopolymer = 1
            previous_base = base

    return SequenceStatistics(
        length=len(normalized_sequence),
        gc_content=gc_count / len(normalized_sequence),
        longest_homopolymer=longest_homopolymer,
    )


def _self_test() -> None:
    original_sequence = "ACGT" * 100

    unchanged = mutate(
        original_sequence,
        rates=MutationRates(),
        seed=42,
    )
    assert unchanged.mutated_sequence == original_sequence
    assert unchanged.total_mutations == 0

    mutated = mutate(
        original_sequence,
        rates=MutationRates(substitution=0.1, insertion=0.05, deletion=0.05),
        seed=42,
    )

    assert mutated.total_mutations > 0
    assert set(mutated.mutated_sequence).issubset(set(DNA_BASES))

    statistics = sequence_statistics("AAACCGGGGTT")

    assert statistics.length == 11
    assert statistics.longest_homopolymer == 4
    assert statistics.gc_content == 6 / 11

    print("Simulator self-test passed.")


if __name__ == "__main__":
    _self_test()