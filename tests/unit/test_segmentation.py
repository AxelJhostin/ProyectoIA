import pytest

from consulta_documental.documentos.segmentation import segment


def test_segments_keep_physical_page_offsets_and_split_long_words():
    text = "   título  abcdefghi y final "
    blocks = [{"id": "block-1", "start_offset": 12, "text": text}]
    pages = [{"number": 2, "blocks": blocks}, {"number": 3, "blocks": []}]
    fragments = segment(pages, max_chars=6)

    assert [f.text for f in fragments] == ["título", "abcdef", "ghi y", "final"]
    for number, fragment in enumerate(fragments, 1):
        assert (fragment.ordinal, fragment.page_number, fragment.block_id) == (number, 2, "block-1")
        assert fragment.text == text[fragment.start_offset - 12 : fragment.end_offset - 12]


def test_zero_character_limit_is_rejected():
    with pytest.raises(ValueError):
        segment([], max_chars=0)
