"""Formatos do JSON das rotas de conteúdo."""

from ninja import Schema


class LinkDoVideo(Schema):
    url: str
    expira_em_segundos: int


class Mensagem(Schema):
    detail: str
