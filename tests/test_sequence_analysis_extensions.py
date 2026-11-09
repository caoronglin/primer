"""Rust-Bio-style lightweight sequence operations exposed over HTTP.

These endpoints reuse the existing pure-Python service layer; they are not
BLAST/Bowtie replacements and do not change primer-design scientific criteria.
"""
from __future__ import annotations

import pytest


# ---------------------------------------------------------------------------
# Service layer
# ---------------------------------------------------------------------------
def test_gc3_content_matches_hand_computed_codons():
    from primer3.web.services.sequence_service import gc3_content

    # ATG GGG TAA -> third bases G,G,A -> 2/3 GC
    assert gc3_content("ATGGGGTAA") == pytest.approx(2 / 3)
    assert gc3_content("ATGAAATAA") == pytest.approx(1 / 3)
    assert gc3_content("") == 0.0


def test_gc3_content_ignores_incomplete_trailing_codon():
    from primer3.web.services.sequence_service import gc3_content

    # Only complete codons are counted; the trailing "AT" is not a codon.
    assert gc3_content("ATGAT") == pytest.approx(1 / 1)


def test_translate_uses_standard_code_and_stops_at_stop_codon():
    from primer3.web.services.sequence_service import translate_sequence

    assert translate_sequence("ATGGGGTAA") == "MG*"
    assert translate_sequence("ATGGGGTAA", frame=1) == "WG"
    assert translate_sequence("ATGNNNTAA") == "MX*"


def test_translate_rejects_invalid_frame():
    from primer3.web.errors import ValidationError
    from primer3.web.services.sequence_service import translate_sequence

    with pytest.raises(ValidationError):
        translate_sequence("ATG", frame=3)
    with pytest.raises(ValidationError):
        translate_sequence("ATG", frame=-1)


def test_find_orfs_reports_forward_and_reverse_hits():
    from primer3.web.services.sequence_service import find_orfs

    # Forward ORF: ATG AAA TAA (9 nt); use a longer min_length to keep it tidy.
    fwd = "ATGGGGGGGTAA"
    hits = find_orfs(fwd, min_length=9, both_strands=True)
    plus = [h for h in hits if h["strand"] == "+"]
    assert plus and plus[0]["start"] == 1
    assert plus[0]["protein_seq"] == "MGG"


def test_find_orfs_min_length_is_bounded():
    from primer3.web.errors import ValidationError
    from primer3.web.services.sequence_service import find_orfs

    with pytest.raises(ValidationError):
        find_orfs("ATGAAATAA", min_length=0)


def test_find_motifs_exact_kmp_positions_and_rc():
    from primer3.web.services.sequence_service import find_motifs

    text = "CGGTCCTGAGGGATTAGCAC"
    result = find_motifs(text, "CCTG")
    assert result["count"] == 1
    assert result["matches"][0]["start"] == 4
    assert result["coordinate_system"] == "zero_based_half_open"
    # EcoRI site is a palindrome: reverse strand hit equals forward hit.
    rc = find_motifs("AAGAATTCAA", "GAATTC", both_strands=True)
    assert rc["count"] == 1
    assert rc["matches"][0]["strand"] == "+"


def test_find_motifs_rejects_empty_or_nondna_motif():
    from primer3.web.errors import ValidationError
    from primer3.web.services.sequence_service import find_motifs

    with pytest.raises(ValidationError):
        find_motifs("ACGT", "")
    with pytest.raises(ValidationError):
        find_motifs("ACGT", "ACGTZ")


def test_find_motifs_reverse_strand_coordinates_map_to_forward_genome():
    from primer3.web.services.sequence_service import find_motifs

    text = "AACTTGAAG"  # reverse complement = CTTCAAGTT
    result = find_motifs(text, "CAA", both_strands=True)
    minus = [m for m in result["matches"] if m["strand"] == "-"]
    assert len(minus) == 1
    hit = minus[0]
    # rc hit [3,6) maps back to the same genomic interval on the forward view.
    assert (hit["start"], hit["end"]) == (3, 6)
    assert text[hit["start"]:hit["end"]] == "TTG"  # revcomp("TTG") == "CAA"
    assert hit["coordinate_system"] == "zero_based_half_open"
    # Forward-genomic coordinates must be ordered even when the single hit is
    # on the reverse strand (the rest of the matches are forward-strand hits).
    starts = [m["start"] for m in result["matches"]]
    assert starts == sorted(starts)


def test_find_motifs_bounded_max_hits():
    from primer3.web.services.sequence_service import find_motifs

    result = find_motifs("AAAAAAAAAA", "A", max_hits=3)
    assert result["count"] == 3
    assert result["truncated"] is True


# ---------------------------------------------------------------------------
# HTTP layer
# ---------------------------------------------------------------------------
def test_http_gc3_endpoint(client):
    response = client.post("/api/v1/sequence/gc3", json={"sequence": "ATGGGGTAA"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["gc3_percent"] == pytest.approx(66.67)
    assert body["codon_count"] == 3


def test_http_translate_endpoint(client):
    response = client.post("/api/v1/sequence/translate", json={"sequence": "ATGGGGTAA"})
    assert response.status_code == 200, response.text
    assert response.json()["protein"] == "MG*"


def test_http_orfs_endpoint(client):
    response = client.post(
        "/api/v1/sequence/orfs", json={"sequence": "ATGGGGGGGTAA", "min_length": 9}
    )
    assert response.status_code == 200, response.text
    assert any(h["strand"] == "+" for h in response.json()["orfs"])


def test_http_motifs_endpoint(client):
    response = client.post(
        "/api/v1/sequence/motifs", json={"sequence": "CGGTCCTGAGGGATTAGCAC", "motif": "CCTG"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["matches"][0]["start"] == 4


def test_http_new_endpoints_reject_empty_sequence(client):
    for route, payload in [
        ("/api/v1/sequence/gc3", {"sequence": ""}),
        ("/api/v1/sequence/translate", {"sequence": ""}),
        ("/api/v1/sequence/orfs", {"sequence": ""}),
        ("/api/v1/sequence/motifs", {"sequence": "", "motif": "ATG"}),
    ]:
        response = client.post(route, json=payload)
        assert 400 <= response.status_code < 500, (route, response.text)


def test_http_translate_rejects_bad_frame(client):
    response = client.post(
        "/api/v1/sequence/translate", json={"sequence": "ATG", "frame": 9}
    )
    assert 400 <= response.status_code < 500, response.text


def test_dead_parse_file_alias_removed():
    """The duplicate alias was removed; callers use parse_uploaded_file."""
    from primer3.web.services.sequence_service import SequenceService

    assert not hasattr(SequenceService, "parse_file")
    assert hasattr(SequenceService, "parse_uploaded_file")


# ---------------------------------------------------------------------------
# Overlapping / self-overlapping motifs: KMP must keep matching after a hit
# without overrunning pattern[j]. These are regression tests for the review on
# the /sequence/motifs KMP search (finding 2118035811950366720).
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text, motif, expected_starts",
    [
        ("AAAAAA", "AAA", [0, 1, 2, 3]),
        ("ATATAT", "ATAT", [0, 2]),
        ("GGGG", "GGG", [0, 1]),
        ("AAAA", "AA", [0, 1, 2]),
    ],
)
def test_find_motifs_self_overlapping_no_500(text, motif, expected_starts):
    from primer3.web.services.sequence_service import find_motifs

    result = find_motifs(text, motif)
    assert result["count"] == len(expected_starts)
    assert [m["start"] for m in result["matches"]] == expected_starts
    assert all(m["end"] == m["start"] + len(motif) for m in result["matches"])
    assert result["truncated"] is False


def test_kmp_find_empty_pattern_is_noop():
    from primer3.web.services.sequence_service import _kmp_find

    assert list(_kmp_find("ACGT", "")) == []


@pytest.mark.parametrize(
    "text, motif, expected_starts",
    [
        ("AAAAAA", "AAA", [0, 1, 2, 3]),
        ("ATATAT", "ATAT", [0, 2]),
    ],
)
def test_http_motifs_self_overlapping(client, text, motif, expected_starts):
    response = client.post(
        "/api/v1/sequence/motifs", json={"sequence": text, "motif": motif}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == len(expected_starts)
    assert [m["start"] for m in body["matches"]] == expected_starts


# ---------------------------------------------------------------------------
# Review regressions: max_hits must be a real integer and reverse-strand hits
# must be ordered by forward-genomic position (finding 2118220493061066752).
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "bad", [0.5, 1.5, 2.5, "abc", None, True, False, float("inf"), float("nan")]
)
def test_find_motifs_rejects_non_integer_max_hits(bad):
    from primer3.web.errors import ValidationError
    from primer3.web.services.sequence_service import find_motifs

    with pytest.raises(ValidationError, match="max_hits"):
        find_motifs("AAAAA", "A", max_hits=bad)


def test_find_motifs_accepts_integral_max_hits():
    from primer3.web.services.sequence_service import find_motifs

    assert find_motifs("AAAAA", "A", max_hits=3)["count"] == 3
    assert find_motifs("AAAAA", "A", max_hits=2.0)["count"] == 2
    assert find_motifs("AAAAA", "A", max_hits="3")["count"] == 3


def test_find_motifs_rejects_max_hits_below_one_after_clamping():
    from primer3.web.errors import ValidationError
    from primer3.web.services.sequence_service import find_motifs

    for bad in (0, -1, 0.0):
        with pytest.raises(ValidationError, match="max_hits"):
            find_motifs("AAAAA", "A", max_hits=bad)


def test_find_motifs_matches_are_sorted_by_forward_position():
    from primer3.web.services.sequence_service import find_motifs

    for text, motif in [("ACGTACGT", "ACG"), ("ACGTACGT", "CG"), ("AACTTGAAG", "CAA")]:
        result = find_motifs(text, motif, both_strands=True)
        starts = [m["start"] for m in result["matches"]]
        assert starts == sorted(starts), (text, motif, starts)
        keys = [(m["start"], m["strand"]) for m in result["matches"]]
        assert keys == sorted(keys), (text, motif, keys)


def test_find_motifs_mixed_strands_are_interleaved_in_forward_order():
    from primer3.web.services.sequence_service import find_motifs

    result = find_motifs("ACGTACGT", "ACG", both_strands=True)
    assert [(m["start"], m["strand"]) for m in result["matches"]] == [
        (0, "+"), (1, "-"), (4, "+"), (5, "-")
    ]


def test_http_motifs_rejects_non_integer_max_hits(client):
    for bad in (0.5, 1.5, True, "abc", None):
        response = client.post(
            "/api/v1/sequence/motifs",
            json={"sequence": "AAAAA", "motif": "A", "max_hits": bad},
        )
        assert 400 <= response.status_code < 500, (bad, response.text)


def test_http_motifs_matches_are_sorted(client):
    response = client.post(
        "/api/v1/sequence/motifs", json={"sequence": "ACGTACGT", "motif": "ACG"}
    )
    assert response.status_code == 200, response.text
    starts = [m["start"] for m in response.json()["matches"]]
    assert starts == sorted(starts)


# ---------------------------------------------------------------------------
# Review regressions: max_hits truncation must keep the LOWEST-position hits
# across BOTH strands, not let the forward strand monopolise the quota and
# drop leading sites (review finding 2119743465232003072).
#
# The full hit set is the merge of "+" occurrences of the motif and "-"
# occurrences of its reverse complement, sorted by (start, strand). The response
# must be a prefix of that set; truncated means tail sites were dropped.
# ---------------------------------------------------------------------------
def test_find_motifs_truncation_keeps_earliest_hits_across_strands():
    from primer3.web.services.sequence_service import find_motifs

    # With a quota of 1 the leading site is the reverse-strand hit at start 2
    # (motif "G" reverse-complement "C" matches "AACGA"[2]). The old code let
    # the forward strand take the quota first and returned start 3 instead.
    result = find_motifs("AACGA", "G", max_hits=1)
    assert [(m["start"], m["strand"]) for m in result["matches"]] == [(2, "-")]
    assert result["count"] == 1
    assert result["truncated"] is True

    result = find_motifs("CCTTTATCT", "AG", max_hits=1)
    assert [(m["start"], m["strand"]) for m in result["matches"]] == [(1, "-")]
    assert result["truncated"] is True


def test_find_motifs_truncated_response_is_prefix_of_full_hit_set():
    from primer3.web.services.sequence_service import find_motifs

    complement = str.maketrans("ACGTN", "TGCAN")

    def full_hits(text, motif, both_strands):
        hits = []
        for i in range(len(text) - len(motif) + 1):
            if text[i:i + len(motif)] == motif:
                hits.append((i, "+"))
        if both_strands:
            rc_motif = motif.translate(complement)[::-1]
            if rc_motif != motif:
                for i in range(len(text) - len(motif) + 1):
                    if text[i:i + len(motif)] == rc_motif:
                        hits.append((i, "-"))
        return sorted(hits, key=lambda x: (x[0], x[1]))

    for text, motif, both in [
        ("ACGTACGTACGT", "ACG", True),
        ("AACGATCGATCGAATT", "GA", True),
        ("CCTTTATCTAGGCTA", "AG", True),
        ("GGGGCCCCAAAATTTT", "GG", True),
        ("AAAAAAAAAA", "A", False),
    ]:
        expected = full_hits(text, motif, both)
        for quota in range(1, len(expected) + 2):
            result = find_motifs(text, motif, both_strands=both, max_hits=quota)
            got = [(m["start"], m["strand"]) for m in result["matches"]]
            assert got == expected[:quota], (text, motif, both, quota, got, expected[:quota])
            assert result["truncated"] is (len(expected) > quota), (
                text, motif, both, quota, result["truncated"]
            )


def test_http_motifs_truncation_keeps_earliest_hits(client):
    response = client.post(
        "/api/v1/sequence/motifs",
        json={"sequence": "AACGA", "motif": "G", "max_hits": 1},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["truncated"] is True
    assert [(m["start"], m["strand"]) for m in body["matches"]] == [(2, "-")]
