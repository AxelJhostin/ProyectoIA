import pytest

from consulta_documental.documentos.provenance import PageProjection
from consulta_documental.documentos.segmentation import index_fragments, segment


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


@pytest.mark.parametrize("compact", [False, True])
def test_rejoins_dispersed_words_with_original_offsets_and_keeps_sentence_boundaries(compact):
    original = " ".join(["Este párrafo tiene una oración reproducible."] * 58)
    blocks = [
        {"id": str(i), "text": word, "start_offset": pos}
        for i, (pos, word) in enumerate(words_at_offsets(original))
    ]
    page = {"number": 3, "blocks": blocks}
    fragments = index_fragments([page], compact)
    mapping = PageProjection(blocks)
    assert len(fragments) > 1
    for fragment in fragments:
        assert fragment.text.endswith("reproducible.") and fragment.page_number == 3
        assert fragment.text.startswith("Este")
        ranges = mapping.ranges(fragment.start_offset, fragment.end_offset)
        assert " ".join(original[r.inicio : r.fin] for r in ranges) == fragment.text


def words_at_offsets(text):
    offset = 0
    for word in text.split():
        yield offset, word
        offset += len(word) + 1
