"""Configurações do app. Nenhum segredo aqui: o app só conhece o endereço da API."""

import os

# Endereço do backend. No PC: o servidor Django local. Em produção: o domínio real.
API_URL = os.environ.get("MENTORIA_API_URL", "http://127.0.0.1:8000/api")
