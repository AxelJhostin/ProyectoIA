from consulta_documental.consultas.conditions import supports_requested_channel
from consulta_documental.consultas.questions import question_parts


def test_recognizes_an_explicit_causal_question_as_a_second_request():
    assert question_parts(
        "¿Quién autoriza las devoluciones y por qué podrían aplazar la inspección?"
    ) == (
        "¿Quién autoriza las devoluciones?",
        "¿Por qué podrían aplazar la inspección?",
    )


def test_preserves_dates_and_a_shared_list_of_entities():
    assert question_parts("¿Quién trabajó el 16 de mayo y qué decidió aquel turno?") == ()
    assert question_parts("¿Cuántas cajas reunieron Cedro y Sauce en total?") == ()


def test_requested_channel_needs_literal_support():
    question = "¿Cómo verifican la compra por correo y por qué podrían aplazarla?"
    assert not supports_requested_channel(question, ["Se verifica el stock y la forma de pago."])
    assert supports_requested_channel(
        question, ["Se solicita una verificación por medio de correo electrónico."]
    )
