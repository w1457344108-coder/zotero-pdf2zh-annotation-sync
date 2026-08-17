from pdf2zh_sync.fingerprint import PageFingerprint
from pdf2zh_sync.page_align import align_pages


def p(text: str, *, width: float = 595.0) -> PageFingerprint:
    tokens = tuple(text.lower().split())
    return PageFingerprint(
        page_index=0,
        normalized_text=" ".join(tokens),
        tokens=tokens,
        anchors=tokens,
        numbers=tuple(token for token in tokens if any(ch.isdigit() for ch in token)),
        width=width,
        height=842.0,
        rotation=0,
        text_hash=text,
    )


def test_alignment_keeps_offset_after_omitted_page():
    result = align_pages(
        source=[p("introduction 2026"), p("references smith 2024")],
        target=[p("introduction 2026"), p("methods table 1"), p("references smith 2024")],
    )
    assert [(pair.source, pair.target) for pair in result.pairs] == [(0, 0), (1, 2)]
    assert result.identity_verified


def test_alignment_accepts_untranslated_tail_and_dual_width():
    result = align_pages(
        source=[p("中文 doi 10.1000 example", width=1190), p("references smith 2024", width=1190)],
        target=[p("methods doi 10.1000 example"), p("references smith 2024"), p("appendix extra")],
    )
    assert [(pair.source, pair.target) for pair in result.pairs] == [(0, 0), (1, 1)]
    assert result.identity_verified


def test_wrong_edition_fails_identity_gate():
    result = align_pages(
        source=[p("taser doi 10.1000 one"), p("smith 2024 table 2")],
        target=[p("unrelated chemistry 1998"), p("different authors 2001")],
    )
    assert not result.identity_verified
    assert "insufficient" in " ".join(result.reasons).lower()
