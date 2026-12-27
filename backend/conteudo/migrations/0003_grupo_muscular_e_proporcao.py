"""Grupo muscular vira lista fixa, vídeo ganha proporção e o banco aprende a ignorar acentos."""

import unicodedata

from django.contrib.postgres.operations import UnaccentExtension
from django.db import migrations, models

# Jeitos comuns de escrever cada grupo, sem acento e em minúsculas.
SINONIMOS = {
    "peito": "peito",
    "peitoral": "peito",
    "costas": "costas",
    "dorsal": "costas",
    "ombro": "ombros",
    "ombros": "ombros",
    "biceps": "biceps",
    "triceps": "triceps",
    "perna": "pernas",
    "pernas": "pernas",
    "gluteo": "gluteos",
    "gluteos": "gluteos",
    "abdomen": "abdomen",
    "abdominal": "abdomen",
    "corpo todo": "corpo_todo",
}


def grupo_padrao(digitado):
    """'Perna' -> 'pernas'. O que não for reconhecido vira 'outro'."""
    sem_acento = unicodedata.normalize("NFKD", digitado).encode("ascii", "ignore").decode()
    return SINONIMOS.get(sem_acento.strip().lower(), "outro")


def arrumar_grupos(apps, schema_editor):
    Exercicio = apps.get_model("conteudo", "Exercicio")
    for exercicio in Exercicio.objects.all():
        exercicio.grupo_muscular = grupo_padrao(exercicio.grupo_muscular)
        exercicio.save(update_fields=["grupo_muscular"])


class Migration(migrations.Migration):
    dependencies = [("conteudo", "0002_video_status")]

    operations = [
        UnaccentExtension(),
        migrations.RunPython(arrumar_grupos, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="exercicio",
            name="grupo_muscular",
            field=models.CharField(
                choices=[
                    ("peito", "Peito"),
                    ("costas", "Costas"),
                    ("ombros", "Ombros"),
                    ("biceps", "Bíceps"),
                    ("triceps", "Tríceps"),
                    ("pernas", "Pernas"),
                    ("gluteos", "Glúteos"),
                    ("abdomen", "Abdômen"),
                    ("corpo_todo", "Corpo todo"),
                    ("outro", "Outro"),
                ],
                max_length=50,
                verbose_name="grupo muscular",
            ),
        ),
        migrations.AddField(
            model_name="video",
            name="proporcao",
            field=models.FloatField(
                default=1.7777777777777777, verbose_name="proporção (largura ÷ altura)"
            ),
        ),
    ]
