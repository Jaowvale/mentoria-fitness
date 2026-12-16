"""Validação de CPF pelos dígitos verificadores.

Os dois últimos dígitos do CPF são calculados a partir dos 9 primeiros.
Conferir a conta aqui evita mandar um CPF digitado errado para o Asaas.
O CPF NÃO é guardado no nosso banco: só passa por aqui a caminho do Asaas.
"""

TAMANHO_CPF = 11


def so_digitos(valor: str) -> str:
    """'529.982.247-25' -> '52998224725'"""
    return "".join(c for c in valor if c.isdigit())


def _digito_verificador(numeros: str) -> int:
    # Cada dígito é multiplicado por um peso que começa em (tamanho + 1) e desce.
    peso_inicial = len(numeros) + 1
    soma = sum(int(d) * (peso_inicial - i) for i, d in enumerate(numeros))
    resto = soma * 10 % 11
    return 0 if resto == 10 else resto


def cpf_valido(valor: str) -> bool:
    cpf = so_digitos(valor)
    if len(cpf) != TAMANHO_CPF:
        return False
    # "111.111.111-11" passa na conta, mas não é um CPF de verdade.
    if cpf == cpf[0] * TAMANHO_CPF:
        return False
    primeiro = _digito_verificador(cpf[:9])
    segundo = _digito_verificador(cpf[:10])
    return cpf[9:] == f"{primeiro}{segundo}"
