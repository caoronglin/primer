"""Sequence operations service."""
from __future__ import annotations

import logging
from typing import Any

from ..errors import ValidationError
from ..genome.orf import (
    CODON_TABLE,
)
from ..genome.orf import (
    find_orfs as _find_orfs,
)
from ..genome.orf import (
    reverse_complement as _revcomp_basic,
)

logger = logging.getLogger(__name__)

VALID_BASES = set("ACGTN")
IUPAC_COMPLEMENT = str.maketrans({
    "A": "T", "T": "A", "G": "C", "C": "G", "N": "N",
    "R": "Y", "Y": "R", "S": "S", "W": "W", "K": "M", "M": "K",
    "B": "V", "V": "B", "D": "H", "H": "D",
    "a": "t", "t": "a", "g": "c", "c": "g", "n": "n",
    "r": "y", "y": "r", "s": "s", "w": "w", "k": "m", "m": "k",
    "b": "v", "v": "b", "d": "h", "h": "d",
})


def clean_sequence(sequence: str) -> str:
    """Normalize FASTA/plain DNA input to uppercase, no whitespace, no FASTA headers."""
    lines = []
    for line in str(sequence).splitlines():
        if line.lstrip().startswith(">"):
            continue
        lines.append(line)
    return "".join("".join(lines).split()).upper()


def reverse_complement(sequence: str) -> str:
    """Return reverse complement of a DNA/IUPAC sequence."""
    cleaned = clean_sequence(sequence)
    return cleaned.translate(IUPAC_COMPLEMENT)[::-1].upper()


def subsequence(sequence: str, start: int, end: int) -> str:
    """Return a 0-based half-open subsequence from cleaned sequence.

    Args:
        sequence: Raw sequence input (FASTA headers allowed).
        start: 0-based start (inclusive).
        end: 0-based end (exclusive).

    Raises:
        ValidationError: If range is invalid.
    """
    cleaned = clean_sequence(sequence)
    if start < 0 or end < start or end > len(cleaned):
        raise ValidationError(
            f"Invalid subsequence range: start={start}, end={end}, length={len(cleaned)}"
        )
    return cleaned[start:end]


def analyze_sequence(seq: str, window_size: int = 60) -> dict[str, Any]:
    """Compute sequence metrics.

    Returns dict with: length, gc_percent, n_count, invalid_count, invalid_characters,
    windows (list of {start, end, gc_percent}), sequence (cleaned).
    """
    cleaned = clean_sequence(seq)
    length = len(cleaned)
    gc_count = cleaned.count("G") + cleaned.count("C")
    n_count = cleaned.count("N")
    invalid_chars = sorted(set(cleaned) - VALID_BASES)
    invalid_count = sum(1 for b in cleaned if b not in VALID_BASES)
    safe_seq = "".join(b for b in cleaned if b in VALID_BASES)

    if window_size < 1:
        window_size = 60

    windows = []
    if cleaned:
        for start in range(0, length, window_size):
            window = cleaned[start:start + window_size]
            w_gc = window.count("G") + window.count("C")
            w_len = len(window)
            windows.append({
                "start": start,
                "end": start + w_len,
                "gc_percent": round(w_gc / w_len * 100, 2) if w_len > 0 else 0.0,
            })

    return {
        "sequence": cleaned,
        "primer3_sequence": safe_seq,
        "length": length,
        "primer3_length": len(safe_seq),
        "gc_count": gc_count,
        "gc_percent": round(gc_count / length * 100, 2) if length > 0 else 0.0,
        "n_count": n_count,
        "invalid_count": invalid_count,
        "invalid_characters": invalid_chars,
        "windows": windows,
    }


def parse_uploaded_file(data: bytes, filename: str) -> list[dict[str, str]]:
    """Parse uploaded file bytes as FASTA/FASTQ/plain sequence.

    Args:
        data: Raw file bytes.
        filename: Original filename (used for format detection).

    Returns:
        List of {id, sequence} dicts.
    """
    text = data.decode("utf-8-sig", errors="replace")
    lower_name = filename.lower() if filename else ""
    stripped = text.lstrip()

    # FASTQ detection
    if lower_name.endswith((".fastq", ".fq")) or stripped.startswith("@"):
        return _parse_fastq(text)

    # FASTA detection
    if lower_name.endswith((".fasta", ".fa", ".fna")) or stripped.startswith(">"):
        return _parse_fasta(text)

    # Plain sequence
    seq = clean_sequence(text)
    if not seq:
        raise ValidationError("Sequence file is empty or contains no valid bases.")
    base_id = filename.rsplit(".", 1)[0] if filename else "sequence"
    return [{"id": base_id or "sequence", "sequence": seq}]


def _parse_fasta(text: str) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    current_id: str | None = None
    current_lines: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith(">"):
            if current_id is not None:
                seq = clean_sequence("\n".join(current_lines))
                if seq:
                    records.append({"id": current_id, "sequence": seq})
            current_id = s[1:].split()[0] if len(s) > 1 else f"seq{len(records) + 1}"
            current_lines = []
        else:
            current_lines.append(s)
    if current_id is not None:
        seq = clean_sequence("\n".join(current_lines))
        if seq:
            records.append({"id": current_id, "sequence": seq})
    if not records:
        raise ValidationError("No valid FASTA records found in file.")
    return records


def _parse_fastq(text: str) -> list[dict[str, str]]:
    lines = [line.rstrip("\n\r") for line in text.splitlines() if line.strip()]
    if len(lines) % 4 != 0:
        raise ValidationError("FASTQ file must contain complete 4-line records.")
    records = []
    for i in range(0, len(lines), 4):
        header, seq_line, plus, _qual = lines[i:i + 4]
        if not header.startswith("@") or not plus.startswith("+"):
            raise ValidationError(f"Invalid FASTQ record at line {i + 1}.")
        rid = header[1:].split()[0] if len(header) > 1 else f"read{i // 4 + 1}"
        seq = clean_sequence(seq_line)
        if seq:
            records.append({"id": rid, "sequence": seq})
    if not records:
        raise ValidationError("No valid FASTQ records found.")
    return records


def clean_strict(sequence: str) -> tuple[str, int]:
    """Filter sequence to strict bases (ACGTN only, uppercase), removing all others.

    Returns (cleaned_sequence, number_of_chars_removed).
    """
    cleaned = clean_sequence(sequence)
    result = []
    removed = 0
    for ch in cleaned:
        if ch in VALID_BASES:
            result.append(ch)
        else:
            removed += 1
    return "".join(result), removed


# Bounded motif search: KMP is O(text + pattern); a hit cap keeps any single
# JSON response small. Reverse-strand hits reuse the shared reverse complement.
_MAX_MOTIF_HITS = 10_000
_MAX_MOTIF_LENGTH = 1_000


def coerce_int(value: Any, key: str) -> int:
    """Coerce a JSON scalar to ``int``; reject bools and non-integral floats."""
    if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
        raise ValidationError(f"{key} must be an integer")
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValidationError(f"{key} must be an integer") from exc


def gc3_content(sequence: str) -> float:
    """Fraction of G/C at the third position of complete codons (0..1)."""
    cleaned = clean_sequence(sequence)
    codons = (cleaned[i:i + 3] for i in range(0, len(cleaned) - 2, 3))
    third = [c[2] for c in codons]
    if not third:
        return 0.0
    return sum(1 for b in third if b in "GC") / len(third)


def translate_sequence(sequence: str, frame: int = 0) -> str:
    """Translate a DNA sequence in one reading frame using the standard code."""
    if frame not in (0, 1, 2):
        raise ValidationError("frame must be 0, 1 or 2")
    cleaned = clean_sequence(sequence)
    protein = []
    for i in range(frame, len(cleaned) - 2, 3):
        aa = CODON_TABLE.get(cleaned[i:i + 3], "X")
        protein.append(aa)
        if aa == "*":
            break
    return "".join(protein)


def find_orfs(
    sequence: str,
    min_length: int = 150,
    both_strands: bool = True,
    seqid: str = "seq",
) -> list[dict]:
    """Expose the shared ORF finder with a bounded minimum length."""
    if min_length < 1:
        raise ValidationError("min_length must be >= 1")
    return _find_orfs(
        clean_sequence(sequence),
        min_length=min_length,
        both_strands=both_strands,
        seqid=seqid,
    )


def _kmp_prefix(pattern: str) -> list[int]:
    prefix = [0] * len(pattern)
    j = 0
    for i in range(1, len(pattern)):
        while j and pattern[i] != pattern[j]:
            j = prefix[j - 1]
        if pattern[i] == pattern[j]:
            j += 1
        prefix[i] = j
    return prefix


def _kmp_find(text: str, pattern: str):
    if not pattern:
        return
    prefix = _kmp_prefix(pattern)
    pattern_len = len(pattern)
    j = 0
    for i, ch in enumerate(text):
        while j and ch != pattern[j]:
            j = prefix[j - 1]
        if j < pattern_len and ch == pattern[j]:
            j += 1
            if j == pattern_len:
                yield i - j + 1
                j = prefix[j - 1]


def find_motifs(
    sequence: str,
    motif: str,
    both_strands: bool = True,
    max_hits: int = _MAX_MOTIF_HITS,
) -> dict[str, Any]:
    """Exact KMP motif search with explicit 0-based half-open coordinates.

    Hits from both strands are merged and sorted by (start, strand) before the
    ``max_hits`` cap is applied, so the response is always the lowest-position
    prefix of the full hit set. ``truncated`` means only trailing sites were
    dropped; it never means leading sites were lost.
    """
    text = clean_sequence(sequence)
    pattern = clean_sequence(motif)
    if not pattern:
        raise ValidationError("motif must not be empty")
    if len(pattern) > _MAX_MOTIF_LENGTH:
        raise ValidationError(f"motif must not exceed {_MAX_MOTIF_LENGTH} characters")
    if set(pattern) - VALID_BASES:
        raise ValidationError("motif must contain only A/C/G/T/N")
    max_hits = min(coerce_int(max_hits, "max_hits"), _MAX_MOTIF_HITS)
    if max_hits < 1:
        raise ValidationError("max_hits must be >= 1")

    rc_pattern = _revcomp_basic(pattern)
    # A palindromic motif reads identically on both strands: its reverse-strand
    # hit is the very same genomic site, already reported on the forward strand.
    palindromic = pattern == rc_pattern

    def collect(haystack_pattern: str, strand: str) -> tuple[list[dict[str, Any]], bool]:
        """Return up to ``max_hits`` smallest-position hits and whether more exist."""
        hits: list[dict[str, Any]] = []
        more = False
        for start in _kmp_find(text, haystack_pattern):
            if len(hits) >= max_hits:
                more = True
                break
            hits.append({
                "start": start,
                "end": start + len(pattern),
                "strand": strand,
                "coordinate_system": "zero_based_half_open",
            })
        return hits, more

    forward, truncated = collect(pattern, "+")
    matches = list(forward)
    if both_strands and not palindromic:
        # A reverse-strand hit is an occurrence of the reverse-complemented
        # motif on the forward text. Searching the forward strand directly keeps
        # these in ascending genomic order (iterating the reverse complement
        # would yield them in descending order), so both strands can be capped
        # independently and still merge into a correct global prefix.
        reverse, rev_truncated = collect(rc_pattern, "-")
        matches.extend(reverse)
        truncated = truncated or rev_truncated

    # Merge both strands, sort by forward-genomic position, THEN cap. The
    # returned list is a genuine prefix of the full sorted hit set, so
    # ``truncated`` means "tail sites were dropped", never "leading sites lost".
    matches.sort(key=lambda m: (m["start"], m["strand"]))
    if len(matches) > max_hits:
        truncated = True
        matches = matches[:max_hits]
    return {
        "motif": pattern,
        "coordinate_system": "zero_based_half_open",
        "count": len(matches),
        "truncated": truncated,
        "matches": matches,
    }


class SequenceService:
    """Provides sequence analysis and manipulation operations."""

    def clean_sequence(self, seq: str) -> str:
        return clean_sequence(seq)

    def clean_strict(self, seq: str) -> tuple[str, int]:
        return clean_strict(seq)

    def reverse_complement(self, seq: str) -> str:
        return reverse_complement(seq)

    def subsequence(self, seq: str, start: int, end: int) -> str:
        return subsequence(seq, start, end)

    def analyze(self, seq: str, window_size: int = 60) -> dict[str, Any]:
        return analyze_sequence(seq, window_size=window_size)

    def parse_uploaded_file(self, data: bytes, filename: str) -> list[dict[str, str]]:
        return parse_uploaded_file(data, filename)

    def gc3_content(self, seq: str) -> float:
        return gc3_content(seq)

    def translate(self, seq: str, frame: int = 0) -> str:
        return translate_sequence(seq, frame=frame)

    def find_orfs(self, seq: str, min_length: int = 150,
                  both_strands: bool = True, seqid: str = "seq") -> list[dict]:
        return find_orfs(seq, min_length=min_length,
                         both_strands=both_strands, seqid=seqid)

    def find_motifs(self, seq: str, motif: str, both_strands: bool = True,
                    max_hits: int = _MAX_MOTIF_HITS) -> dict[str, Any]:
        return find_motifs(seq, motif, both_strands=both_strands, max_hits=max_hits)


# Singleton
_service: SequenceService | None = None


def get_sequence_service() -> SequenceService:
    global _service
    if _service is None:
        _service = SequenceService()
    return _service
