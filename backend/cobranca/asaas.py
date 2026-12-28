"""Cliente da API do Asaas: o único arquivo que conversa com o Asaas.

Documentação: https://docs.asaas.com/reference
- Sandbox (testes, dinheiro de mentira): https://api-sandbox.asaas.com/v3
- Produção: https://api.asaas.com/v3
- A chave vai no cabeçalho `access_token`.

Usa a biblioteca httpx para fazer as requisições HTTP. Nos testes, o
`transport` é trocado por um Asaas falso (veja conftest.py), então nenhum
teste chama a internet.
"""

import logging
from datetime import date
from decimal import Decimal

import httpx

logger = logging.getLogger(__name__)

TEMPO_LIMITE_SEGUNDOS = 15


class ErroAsaas(Exception):
    """Qualquer falha ao falar com o Asaas (fora do ar, chave errada, dado recusado).

    `status` é o código HTTP da resposta; None se o Asaas nem respondeu.
    """

    def __init__(self, mensagem: str, status: int | None = None):
        super().__init__(mensagem)
        self.status = status


def _codigos_de_erro(resposta: httpx.Response) -> str:
    """Só os códigos de erro (ex.: 'invalid_cpfCnpj').

    A descrição do Asaas pode repetir dados do aluno, como o CPF, e log
    não é lugar de dado pessoal (LGPD). O código basta para achar o problema.
    """
    try:
        erros = resposta.json().get("errors") or []
        return ", ".join(str(e.get("code", "?")) for e in erros) or "sem código"
    except ValueError:
        return "resposta sem JSON"


class ClienteAsaas:
    def __init__(self, api_key: str, base_url: str, transport: httpx.BaseTransport | None = None):
        if not api_key:
            raise ErroAsaas("ASAAS_API_KEY não está configurada no .env.")
        self._http = httpx.Client(
            base_url=base_url,
            headers={"access_token": api_key, "User-Agent": "mentoria-fitness"},
            timeout=TEMPO_LIMITE_SEGUNDOS,
            transport=transport,
        )

    def _requisitar(self, metodo: str, caminho: str, **opcoes) -> dict:
        """Faz a chamada e transforma qualquer problema em ErroAsaas."""
        try:
            resposta = self._http.request(metodo, caminho, **opcoes)
        except httpx.HTTPError as erro:
            logger.error("Asaas inacessível em %s %s: %s", metodo, caminho, erro)
            raise ErroAsaas("Não foi possível conectar ao Asaas.") from erro

        if resposta.is_error:
            logger.error(
                "Asaas recusou %s %s (%s): %s",
                metodo,
                caminho,
                resposta.status_code,
                _codigos_de_erro(resposta),
            )
            raise ErroAsaas(
                f"O Asaas respondeu com erro {resposta.status_code}.", status=resposta.status_code
            )
        return resposta.json()

    def criar_cliente(
        self, *, nome: str, cpf: str, email: str, telefone: str, referencia: str
    ) -> str:
        """Cadastra o pagador no Asaas e devolve o ID dele (ex.: 'cus_123')."""
        dados = {
            "name": nome,
            "cpfCnpj": cpf,
            "email": email,
            "mobilePhone": telefone or None,
            "externalReference": referencia,
        }
        return self._requisitar("POST", "/customers", json=dados)["id"]

    def criar_assinatura(
        self,
        *,
        cliente_id: str,
        valor: Decimal,
        primeiro_vencimento: date,
        descricao: str,
        referencia: str,
    ) -> str:
        """Cria a cobrança mensal recorrente e devolve o ID (ex.: 'sub_123').

        billingType UNDEFINED: o aluno escolhe Pix, boleto ou cartão na página do Asaas.
        """
        dados = {
            "customer": cliente_id,
            "billingType": "UNDEFINED",
            "value": float(valor),
            "nextDueDate": primeiro_vencimento.isoformat(),
            "cycle": "MONTHLY",
            "description": descricao,
            "externalReference": referencia,
        }
        return self._requisitar("POST", "/subscriptions", json=dados)["id"]

    def link_da_primeira_cobranca(self, assinatura_id: str) -> str | None:
        """Link da página de pagamento (invoiceUrl), se a cobrança já foi gerada."""
        resposta = self._requisitar("GET", f"/subscriptions/{assinatura_id}/payments")
        cobrancas = resposta.get("data") or []
        return cobrancas[0].get("invoiceUrl") if cobrancas else None

    def remover_assinatura(self, assinatura_id: str) -> None:
        """Encerra a recorrência. O Asaas apaga as cobranças pendentes e avisa por webhook."""
        self._requisitar("DELETE", f"/subscriptions/{assinatura_id}")

    def existe(self, tipo: str, identificador: str) -> bool:
        """`tipo` é "subscriptions" ou "customers". O que foi apagado conta como inexistente."""
        try:
            dados = self._requisitar("GET", f"/{tipo}/{identificador}")
        except ErroAsaas as erro:
            if erro.status == httpx.codes.NOT_FOUND:
                return False
            raise
        return not dados.get("deleted")
