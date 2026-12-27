"""O grupo muscular virou lista fixa: a migração arruma o que foi digitado à mão."""

from importlib import import_module

import pytest

grupo_padrao = import_module("conteudo.migrations.0003_grupo_muscular_e_proporcao").grupo_padrao


@pytest.mark.parametrize(
    ("digitado", "esperado"),
    [
        ("perna", "pernas"),
        ("Pernas", "pernas"),
        (" TRÍCEPS ", "triceps"),
        ("Glúteo", "gluteos"),
        ("abdominal", "abdomen"),
        ("qualquer coisa", "outro"),
        ("", "outro"),
    ],
)
def test_converte_o_texto_livre_para_a_lista(digitado, esperado):
    assert grupo_padrao(digitado) == esperado
