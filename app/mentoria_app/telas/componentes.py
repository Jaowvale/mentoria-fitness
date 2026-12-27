"""Peças repetidas entre as telas (DRY: escritas uma vez, usadas em todas)."""

import flet as ft

from mentoria_app import tema


def tela(route: str, titulo: str, controles: list, acoes: list | None = None) -> ft.View:
    """Uma tela padrão: barra no topo e conteúdo centralizado, com rolagem."""
    return ft.View(
        route=route,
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


def texto_de_erro() -> ft.Text:
    """Começa invisível; a tela preenche quando algo dá errado."""
    return ft.Text("", color=tema.COR_ERRO, visible=False)


def mostrar_erro(campo: ft.Text, mensagem: str) -> None:
    campo.value = mensagem
    campo.visible = bool(mensagem)


def carregando() -> ft.ProgressRing:
    return ft.ProgressRing(width=24, height=24, visible=False)


def cartao(titulo: str, conteudo: list, etiqueta: str | None = None) -> ft.Card:
    """Cartão com título. `etiqueta` mostra um selo pequeno, ex.: "exemplo"."""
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
