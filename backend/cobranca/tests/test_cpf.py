"""O CPF é conferido pelos dígitos verificadores antes de ir ao Asaas."""

import pytest

from cobranca.cpf import cpf_valido, so_digitos


@pytest.mark.parametrize("cpf", ["529.982.247-25", "52998224725", "111.444.777-35"])
def test_cpf_valido(cpf):
    assert cpf_valido(cpf)


@pytest.mark.parametrize(
    "cpf",
    [
        "529.982.247-26",  # dígito verificador errado
        "111.111.111-11",  # todos iguais: passa na conta, mas não existe
        "1234567890",  # curto demais
        "",
        "abc.def.ghi-jk",
    ],
)
def test_cpf_invalido(cpf):
    assert not cpf_valido(cpf)


def test_so_digitos_tira_pontos_e_traco():
    assert so_digitos("529.982.247-25") == "52998224725"
