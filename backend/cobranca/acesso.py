from django.db import models


class Recurso(models.TextChoices):
    BIBLIOTECA = "biblioteca"
    TREINOS = "treinos"
    COMUNIDADE = "comunidade"
    CHAT_PRIVADO = "chat_privado"
    MENTORIAS_AO_VIVO = "mentorias_ao_vivo"
