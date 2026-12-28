"""Cliente da API do backend: o único lugar do app que faz requisições HTTP.

As telas nunca falam com o servidor direto: chamam os métodos daqui. Assim,
se uma rota mudar, só este arquivo muda. Toda falha vira um `ErroApi` com uma
mensagem em português que pode ir direto para a tela.
"""

import httpx

TEMPO_LIMITE_SEGUNDOS = 15
TEMPO_LIMITE_DA_FOTO = 60  # internet de celular pode demorar para mandar

# O nosso backend está bem, mas o Asaas ou a fila de e-mails não: ele explica o motivo.
SERVICO_DE_FORA_FALHOU = {httpx.codes.BAD_GATEWAY, httpx.codes.SERVICE_UNAVAILABLE}

SEM_CONEXAO = "Sem conexão com o servidor. Verifique a internet e tente de novo."
MUITAS_TENTATIVAS = "Muitas tentativas seguidas. Espere alguns minutos e tente de novo."
ERRO_NO_SERVIDOR = "O servidor teve um problema. Tente de novo em instantes."
SESSAO_EXPIRADA = "Sua sessão expirou. Entre de novo."

# Nome técnico do campo na API -> nome que o aluno vê na tela.
NOMES_DOS_CAMPOS = {
    "email": "e-mail",
    "senha": "senha",
    "nome": "nome",
    "telefone": "telefone",
    "codigo": "código",
    "cpf": "CPF",
    "plano_id": "plano",
    "texto": "mensagem",
    "foto": "foto",
    "treinos_feitos": "treinos",
    "disposicao": "disposição",
    "dor": "dor",
    "comentario": "comentário",
}


class ErroApi(Exception):
    """Falha ao falar com o backend. `str(erro)` é a mensagem para o aluno."""

    def __init__(self, mensagem: str, status: int | None = None):
        super().__init__(mensagem)
        self.status = status


class ClienteApi:
    """Fala com o backend. `token` vazio = aluno ainda não entrou."""

    def __init__(
        self,
        base_url: str,
        token: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self._transport = transport  # os testes passam um servidor falso aqui

    def autenticado(self, token: str) -> "ClienteApi":
        """Devolve um cliente NOVO com o token; o original continua sem login."""
        return ClienteApi(self.base_url, token=token, transport=self._transport)

    # Contas

    def cadastrar(
        self, nome: str, email: str, senha: str, aceita_termos: bool, telefone: str = ""
    ) -> dict:
        dados = {
            "nome": nome,
            "email": email,
            "senha": senha,
            "telefone": telefone,
            "aceita_termos": aceita_termos,
        }
        return self._pedir("POST", "/contas/cadastro", json=dados)

    def entrar(self, email: str, senha: str) -> str:
        """Devolve o token de acesso."""
        resposta = self._pedir("POST", "/contas/login", json={"email": email, "senha": senha})
        return resposta["token"]

    def eu(self) -> dict:
        return self._pedir("GET", "/contas/eu")

    def sair(self) -> None:
        self._pedir("POST", "/contas/sair")

    def pedir_codigo(self, email: str) -> str:
        """Esqueci minha senha. Devolve o aviso, que é igual com e sem conta."""
        return self._pedir("POST", "/contas/senha/codigo", json={"email": email})["detail"]

    def trocar_senha(self, email: str, codigo: str, senha: str) -> str:
        """Devolve o token: quem troca a senha já entra."""
        dados = {"email": email, "codigo": codigo, "senha": senha}
        return self._pedir("POST", "/contas/senha", json=dados)["token"]

    def apagar_conta(self, senha: str) -> None:
        self._pedir("DELETE", "/contas/eu", json={"senha": senha})

    # Cobrança

    def planos(self) -> list[dict]:
        return self._pedir("GET", "/cobranca/planos")

    def minha_assinatura(self) -> dict | None:
        """None quando o aluno ainda não assinou nenhum plano."""
        try:
            return self._pedir("GET", "/cobranca/minha-assinatura")
        except ErroApi as erro:
            if erro.status == httpx.codes.NOT_FOUND:
                return None
            raise

    def assinar(self, plano_id: int, cpf: str) -> dict:
        return self._pedir("POST", "/cobranca/assinar", json={"plano_id": plano_id, "cpf": cpf})

    def cancelar_plano(self) -> None:
        """Só faz o pedido: o plano termina quando o Asaas confirmar ao backend."""
        self._pedir("POST", "/cobranca/cancelar")

    # Biblioteca e treinos

    def exercicios(
        self, busca: str = "", grupo: str | None = None, nivel: str | None = None
    ) -> list[dict]:
        filtros = {"busca": busca.strip(), "grupo": grupo, "nivel": nivel}
        escolhidos = {nome: valor for nome, valor in filtros.items() if valor}
        return self._pedir("GET", "/conteudo/exercicios", params=escolhidos)

    def filtros_da_biblioteca(self) -> dict:
        return self._pedir("GET", "/conteudo/exercicios/filtros")

    def exercicio(self, exercicio_id: int) -> dict:
        return self._pedir("GET", f"/conteudo/exercicios/{exercicio_id}")

    def link_do_video(self, video_id: int) -> dict:
        """Link assinado, que vence em minutos: peça só na hora de tocar."""
        return self._pedir("GET", f"/conteudo/videos/{video_id}/assistir")

    def treinos(self) -> list[dict]:
        return self._pedir("GET", "/conteudo/treinos")

    def treino(self, treino_id: int) -> dict:
        return self._pedir("GET", f"/conteudo/treinos/{treino_id}")

    # Chat

    def minha_conversa(self) -> dict:
        return self._pedir("GET", "/mentoria/conversa")

    def conversas(self) -> list[dict]:
        """Só a instrutora."""
        return self._pedir("GET", "/mentoria/conversas")

    def mensagens(self, conversa_id: int, antes_de: int | None = None) -> dict:
        """As mais recentes, ou as anteriores à mensagem `antes_de`."""
        filtro = {"antes_de": antes_de} if antes_de else None
        return self._pedir("GET", f"/mentoria/conversas/{conversa_id}/mensagens", params=filtro)

    def enviar_mensagem(self, conversa_id: int, texto: str) -> dict:
        caminho = f"/mentoria/conversas/{conversa_id}/mensagens"
        return self._pedir("POST", caminho, json={"texto": texto})

    def enviar_foto(self, conversa_id: int, legenda: str, foto: bytes) -> dict:
        resposta = self._requisitar(
            "POST",
            f"/mentoria/conversas/{conversa_id}/fotos",
            tempo_limite=TEMPO_LIMITE_DA_FOTO,
            data={"texto": legenda},
            files={"foto": ("foto", foto)},
        )
        return resposta.json()

    def foto(self, mensagem_id: int) -> bytes:
        return self._requisitar("GET", f"/mentoria/mensagens/{mensagem_id}/foto").content

    def marcar_como_lida(self, conversa_id: int) -> None:
        self._pedir("POST", f"/mentoria/conversas/{conversa_id}/lida")

    def resolver_conversa(self, conversa_id: int) -> None:
        self._pedir("POST", f"/mentoria/conversas/{conversa_id}/resolver")

    # Check-in semanal

    def checkin_da_semana(self) -> dict:
        return self._pedir("GET", "/mentoria/checkin")

    def responder_checkin(self, **respostas) -> dict:
        return self._pedir("POST", "/mentoria/checkin", json=respostas)

    def checkins(self, conversa_id: int) -> list[dict]:
        """Os últimos, do mais novo para o mais antigo."""
        return self._pedir("GET", f"/mentoria/conversas/{conversa_id}/checkins")

    # Mentorias ao vivo

    def mentorias(self) -> dict:
        """{"proximas": [...], "gravacoes": [...]}. O link só vem perto da hora."""
        return self._pedir("GET", "/mentorias")

    def participar(self, mentoria_id: int) -> None:
        self._pedir("POST", f"/mentorias/{mentoria_id}/inscricao")

    def desistir(self, mentoria_id: int) -> None:
        self._pedir("DELETE", f"/mentorias/{mentoria_id}/inscricao")

    def marcar_presenca(self, mentoria_id: int) -> None:
        self._pedir("POST", f"/mentorias/{mentoria_id}/entrar")

    # Comunidade

    def salas(self) -> list[dict]:
        return self._pedir("GET", "/comunidade/salas")

    def avisos(self) -> list[dict]:
        """Mensagens fixadas pela instrutora nas salas do plano."""
        return self._pedir("GET", "/comunidade/avisos")

    def mensagens_da_sala(self, sala_id: int, antes_de: int | None = None) -> dict:
        filtro = {"antes_de": antes_de} if antes_de else None
        return self._pedir("GET", f"/comunidade/salas/{sala_id}/mensagens", params=filtro)

    def enviar_na_sala(self, sala_id: int, texto: str) -> dict:
        caminho = f"/comunidade/salas/{sala_id}/mensagens"
        return self._pedir("POST", caminho, json={"texto": texto})

    # Por dentro

    def _pedir(self, metodo: str, caminho: str, **opcoes):
        """Pede e devolve o JSON da resposta (None se vier vazia)."""
        resposta = self._requisitar(metodo, caminho, **opcoes)
        return resposta.json() if resposta.content else None

    def _requisitar(
        self, metodo: str, caminho: str, tempo_limite: int = TEMPO_LIMITE_SEGUNDOS, **opcoes
    ) -> httpx.Response:
        """`opcoes` vai direto para o httpx: json, params, data, files."""
        cabecalhos = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            with httpx.Client(transport=self._transport, timeout=tempo_limite) as http:
                resposta = http.request(
                    metodo, self.base_url + caminho, headers=cabecalhos, **opcoes
                )
        except httpx.HTTPError as erro:  # sem internet, servidor desligado, demora demais
            raise ErroApi(SEM_CONEXAO) from erro

        if resposta.is_success:
            return resposta
        raise ErroApi(_mensagem_de_erro(resposta), status=resposta.status_code)


def _mensagem_de_erro(resposta: httpx.Response) -> str:
    """Transforma a resposta de erro do backend num texto para o aluno."""
    if resposta.status_code == httpx.codes.TOO_MANY_REQUESTS:
        return MUITAS_TENTATIVAS
    if resposta.is_server_error and resposta.status_code not in SERVICO_DE_FORA_FALHOU:
        return ERRO_NO_SERVIDOR  # nunca mostrar detalhe técnico do servidor

    try:
        detalhe = resposta.json().get("detail")
    except ValueError:
        detalhe = None

    if isinstance(detalhe, str):
        return detalhe
    if isinstance(detalhe, list) and all(isinstance(item, str) for item in detalhe):
        return "\n".join(detalhe)  # ex.: várias regras de senha
    if isinstance(detalhe, list):
        return _campos_invalidos(detalhe)
    if resposta.status_code == httpx.codes.UNAUTHORIZED:
        return SESSAO_EXPIRADA
    return ERRO_NO_SERVIDOR


def _campos_invalidos(erros: list) -> str:
    """Erro 422 do Ninja: lista técnica de campos. Mostra só o nome dos campos."""
    campos = []
    for erro in erros:
        caminho = erro.get("loc", []) if isinstance(erro, dict) else []
        if not caminho:
            continue
        campo = NOMES_DOS_CAMPOS.get(str(caminho[-1]), str(caminho[-1]))
        if campo not in campos:
            campos.append(campo)
    if not campos:
        return "Confira os dados preenchidos."
    rotulo = "o campo" if len(campos) == 1 else "os campos"
    return f"Confira {rotulo}: {', '.join(campos)}."
