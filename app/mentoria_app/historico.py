"""Contas com a lista de mensagens de uma conversa. Nada de tela aqui, só listas.

Cada função devolve uma lista NOVA; a original fica como estava.
"""


def juntar(*listas: list[dict]) -> list[dict]:
    """Une as listas sem repetir, da mais antiga para a mais nova.

    A mesma mensagem pode chegar duas vezes: na resposta de quem enviou e no
    aviso ao vivo. Vale a versão que chegou por último.
    """
    por_id = {mensagem["id"]: mensagem for lista in listas for mensagem in lista}
    return [por_id[numero] for numero in sorted(por_id)]


def atualizar(atuais: list[dict], tem_mais: bool, pagina: dict) -> tuple[list[dict], bool]:
    """O que mostrar ao receber de novo a página mais recente: (mensagens, tem_mais).

    Se ela encosta no que já estava na tela, junta. Se não encosta, faltam mensagens
    no meio: recomeça pela página, e o botão "Ver mensagens antigas" traz o resto.
    """
    recentes = pagina["mensagens"]
    if {m["id"] for m in atuais} & {m["id"] for m in recentes}:
        return juntar(atuais, recentes), tem_mais
    ultima = recentes[-1]["id"] if recentes else 0
    chegaram_ao_vivo = [m for m in atuais if m["id"] > ultima]
    return juntar(recentes, chegaram_ao_vivo), pagina["tem_mais"]


def marcar_lidas(mensagens: list[dict], da_instrutora: bool) -> list[dict]:
    """Marca como lidas as mensagens escritas por um dos lados."""
    return [
        {**mensagem, "lida": True} if mensagem["da_instrutora"] == da_instrutora else mensagem
        for mensagem in mensagens
    ]


def tem_nova_para(mensagens: list[dict], instrutora: bool) -> bool:
    """Há mensagem do outro lado que esta pessoa ainda não leu?"""
    return any(m["da_instrutora"] != instrutora and not m["lida"] for m in mensagens)
