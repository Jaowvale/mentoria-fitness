"""Configurações do app. Nenhum segredo aqui: o app só conhece o endereço da API."""

import os
import tempfile
from pathlib import Path

# Endereço do backend. No PC: o servidor Django local. Em produção: o domínio real.
API_URL = os.environ.get("MENTORIA_API_URL", "http://127.0.0.1:8000/api")

# Fotos do chat. O limite é o mesmo do backend, que confere de novo.
TAMANHO_MAXIMO_DA_FOTO = 10 * 1024 * 1024  # bytes
# Só na versão web: por onde a foto passa antes de ir ao backend (veja seletor_de_foto.py).
PASTA_DE_ENVIOS = Path(tempfile.gettempdir()) / "mentoria-fitness-envios"
