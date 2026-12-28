"""Peças repetidas entre as telas (DRY: escritas uma vez, usadas em todas)."""

import flet as ft

from mentoria_app import tema
from mentoria_app.api import ErroApi

SEM_LOGIN = 401
SEM_PERMISSAO = 403

# Menu de baixo: ao alcance do polegar, como nos apps de celular. No máximo 5 itens,
# senão os nomes não cabem.
MENU = [
    ("/inicio", "Início", ft.Icons.HOME_OUTLINED, ft.Icons.HOME),
    ("/biblioteca", "Biblioteca", ft.Icons.VIDEO_LIBRARY_OUTLINED, ft.Icons.VIDEO_LIBRARY),
    ("/treinos", "Treinos", ft.Icons.FITNESS_CENTER_OUTLINED, ft.Icons.FITNESS_CENTER),
    ("/comunidade", "Comunidade", ft.Icons.GROUPS_OUTLINED, ft.Icons.GROUPS),
    ("/mentoria", "Chat", ft.Icons.CHAT_OUTLINED, ft.Icons.CHAT),
]
MENU_DA_INSTRUTORA = [
    ("/conversas", "Conversas", ft.Icons.CHAT_OUTLINED, ft.Icons.CHAT),
    ("/comunidade", "Comunidade", ft.Icons.GROUPS_OUTLINED, ft.Icons.GROUPS),
    *[item for item in MENU if item[0] in ("/biblioteca", "/treinos")],
]


def tela(
    route: str,
    titulo: str,
    controles: list,
    acoes: list | None = None,
    menu: ft.NavigationBar | None = None,
) -> ft.View:
    """Uma tela padrão: barra no topo e conteúdo centralizado, com rolagem."""
    return ft.View(
        route=route,
        navigation_bar=menu,
        appbar=ft.AppBar(title=ft.Text(titulo), actions=acoes or []),
        scroll=ft.ScrollMode.AUTO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.Container(
                width=tema.LARGURA_MAXIMA,
                padding=20,
                content=ft.Column(
                    controles,
                    spacing=16,
                    horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                ),
            )
        ],
    )


def menu(app, atual: str) -> ft.NavigationBar:
    """Barra de navegação das telas principais, com a `atual` marcada."""
    itens = MENU_DA_INSTRUTORA if app.instrutora else MENU
    enderecos = [endereco for endereco, *_ in itens]

    async def ao_trocar(evento):
        await app.ir(enderecos[evento.control.selected_index])

    return ft.NavigationBar(
        selected_index=enderecos.index(atual),
        on_change=ao_trocar,
        destinations=[
            ft.NavigationBarDestination(label=nome, icon=icone, selected_icon=icone_marcado)
            for _, nome, icone, icone_marcado in itens
        ],
    )


def item_de_lista(icone, titulo: str, detalhe: str, ao_tocar=None) -> ft.Card:
    """Linha tocável de uma lista. Sem `ao_tocar`, fica só informativa (sem a setinha)."""
    return ft.Card(
        content=ft.ListTile(
            leading=ft.Icon(icone),
            title=ft.Text(titulo),
            subtitle=ft.Text(detalhe),
            trailing=ft.Icon(ft.Icons.CHEVRON_RIGHT) if ao_tocar else None,
            on_click=ao_tocar,
        )
    )


def item_de_conversa(
    icone, titulo: str, previa: str, ao_lado: list, ao_tocar, destaque: bool = False
) -> ft.Card:
    """Linha de uma lista de conversas ou salas: nome, começo da última mensagem e hora."""
    peso = ft.FontWeight.BOLD if destaque else ft.FontWeight.NORMAL
    return ft.Card(
        content=ft.ListTile(
            leading=ft.Icon(icone),
            title=ft.Text(titulo, weight=peso),
            subtitle=ft.Text(previa, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
            trailing=ft.Column(ao_lado, tight=True, horizontal_alignment=ft.CrossAxisAlignment.END),
            on_click=ao_tocar,
        )
    )


def esperando() -> ft.Row:
    return ft.Row([ft.ProgressRing()], alignment=ft.MainAxisAlignment.CENTER)


def vazio(icone, mensagem: str) -> ft.Container:
    """O que aparece quando não há nada para mostrar."""
    return ft.Container(
        padding=32,
        content=ft.Column(
            [
                ft.Icon(icone, size=48, color=ft.Colors.OUTLINE),
                ft.Text(mensagem, text_align=ft.TextAlign.CENTER),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def aviso_de_falha(app, falha: ErroApi) -> ft.Column:
    """Mensagem de erro com a saída certa: ver os planos ou entrar de novo."""
    controles = [ft.Text(str(falha), color=tema.COR_ERRO)]
    if falha.status == SEM_PERMISSAO:

        async def ver_planos(_=None):
            await app.ir("/planos")

        controles.append(ft.FilledButton("Ver planos", on_click=ver_planos))
    elif falha.status == SEM_LOGIN:

        async def entrar_de_novo(_=None):
            await app.sair()

        controles.append(ft.FilledButton("Entrar de novo", on_click=entrar_de_novo))
    return ft.Column(controles)


def texto_de_erro() -> ft.Text:
    """Começa invisível; a tela preenche quando algo dá errado."""
    return ft.Text("", color=tema.COR_ERRO, visible=False)


def mostrar_erro(campo: ft.Text, mensagem: str) -> None:
    campo.value = mensagem
    campo.visible = bool(mensagem)


def carregando() -> ft.ProgressRing:
    return ft.ProgressRing(width=24, height=24, visible=False)


def cartao(titulo: str, conteudo: list, etiqueta: str | None = None) -> ft.Card:
    """Cartão com título. `etiqueta` mostra um selo pequeno, ex.: "inscrição feita"."""
    cabecalho = [ft.Text(titulo, size=16, weight=ft.FontWeight.BOLD, expand=True)]
    if etiqueta:
        cabecalho.append(selo(etiqueta))
    return ft.Card(
        content=ft.Container(
            padding=16,
            content=ft.Column([ft.Row(cabecalho), *conteudo], spacing=8),
        )
    )


def selo(texto: str) -> ft.Container:
    return ft.Container(
        content=ft.Text(texto, size=12),
        padding=ft.Padding.symmetric(horizontal=8, vertical=2),
        border_radius=12,
        bgcolor=ft.Colors.SECONDARY_CONTAINER,
    )


def botao_de_perigo(texto: str, ao_tocar) -> ft.OutlinedButton:
    """Para o que não dá para desfazer. Sempre abre um `confirmar` antes."""
    return ft.OutlinedButton(texto, on_click=ao_tocar, style=ft.ButtonStyle(color=tema.COR_ERRO))


def confirmar(app, *, titulo: str, conteudo: list, botao: str, acao, depois) -> None:
    """Janela "tem certeza?". `acao` faz o pedido; se falhar, o motivo aparece na janela,
    que continua aberta. Se der certo, a janela fecha e `depois` roda.

    O outro botão é "Voltar", e não "Cancelar", para não confundir com cancelar o plano.
    """
    erro = texto_de_erro()

    def fechar(_=None):
        app.page.pop_dialog()

    async def ao_confirmar(_=None):
        confirma.disabled = True
        mostrar_erro(erro, "")
        app.page.update()
        try:
            await acao()
        except ErroApi as falha:
            mostrar_erro(erro, str(falha))
            confirma.disabled = False
            app.page.update()
            return
        fechar()
        await depois()

    confirma = ft.FilledButton(
        botao, on_click=ao_confirmar, style=ft.ButtonStyle(bgcolor=tema.COR_ERRO)
    )
    app.page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=ft.Text(titulo),
            content=ft.Column([*conteudo, erro], tight=True, spacing=16),
            actions=[ft.TextButton("Voltar", on_click=fechar), confirma],
        )
    )
