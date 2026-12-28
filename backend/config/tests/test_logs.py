"""Em produção (DEBUG desligado), um erro grave precisa aparecer no terminal do servidor."""

import os
import subprocess
import sys

from django.conf import settings

# Roda num processo separado: o pytest troca a configuração de log do processo dele.
PROVOCAR_ERRO = """
import django
django.setup()
from django.test import Client
import cobranca.api
cobranca.api.Plano = None
resposta = Client(raise_request_exception=False).get("/api/cobranca/planos")
print(resposta.status_code, resposta.content.decode())
"""


def provocar_erro(debug: str) -> subprocess.CompletedProcess:
    ambiente = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_DEBUG": debug,
        "DJANGO_ALLOWED_HOSTS": "testserver",
        "PYTHONIOENCODING": "utf-8",
    }
    return subprocess.run(
        [sys.executable, "-c", PROVOCAR_ERRO],
        cwd=settings.BASE_DIR,
        env=ambiente,
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )


def test_erro_500_aparece_no_log_e_nao_na_resposta():
    resultado = provocar_erro(debug="False")

    assert resultado.stdout.startswith("500")
    assert "Traceback" not in resultado.stdout  # quem usa o app não vê detalhe técnico
    assert resultado.stderr.count("Traceback") == 1  # uma vez só, sem repetição
    assert "/api/cobranca/planos" in resultado.stderr
