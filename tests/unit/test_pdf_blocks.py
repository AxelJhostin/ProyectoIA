from consulta_documental.documentos.extraction import page_blocks


def test_offsets_point_into_original_page_text():
    text = "  Título verificable\n\nPárrafo con información.  \n\n   Otro párrafo."
    page = page_blocks(text, "revision", 2)

    assert [block.text for block in page.blocks] == [
        "Título verificable",
        "Párrafo con información.",
        "Otro párrafo.",
    ]
    for block in page.blocks:
        assert block.page_number == 2
        assert text[block.start_offset : block.end_offset] == block.text
