"""O que acontece sozinho quando uma mensagem é apagada."""

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from mentoria.models import MensagemPrivada


@receiver(post_delete, sender=MensagemPrivada)
def apagar_foto(sender, instance, **_):
    """O Django apaga a linha do banco, mas deixa o arquivo no disco (LGPD).

    Vale também quando a conta inteira é apagada. Só depois de o banco confirmar:
    se a exclusão for desfeita, a foto continua lá.
    """
    if instance.anexo:
        nome, pasta = instance.anexo.name, instance.anexo.storage
        transaction.on_commit(lambda: pasta.delete(nome), robust=True)
