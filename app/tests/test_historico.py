"""Lista de mensagens da conversa: juntar, não repetir e marcar lidas."""

from mentoria_app import historico


def msg(numero, da_instrutora=False, lida=False):
    return {"id": numero, "texto": f"m{numero}", "da_instrutora": da_instrutora, "lida": lida}


def test_mensagem_que_chega_duas_vezes_aparece_uma_so():
    """Quem envia recebe a resposta da API e também o aviso ao vivo."""
    assert historico.juntar([msg(1)], [msg(2)], [msg(2)]) == [msg(1), msg(2)]


def test_ordem_e_sempre_da_mais_antiga_para_a_mais_nova():
    juntas = historico.juntar([msg(5), msg(6)], [msg(3), msg(4)])

    assert [m["id"] for m in juntas] == [3, 4, 5, 6]


def test_versao_nova_da_mesma_mensagem_vence():
    assert historico.juntar([msg(1)], [msg(1, lida=True)]) == [msg(1, lida=True)]


def test_marcar_lidas_muda_so_um_lado_e_nao_altera_a_lista_original():
    original = [msg(1), msg(2, da_instrutora=True)]

    novas = historico.marcar_lidas(original, da_instrutora=True)

    assert [m["lida"] for m in novas] == [False, True]
    assert [m["lida"] for m in original] == [False, False]


def test_tem_recebida_nao_lida():
    dela = [msg(1, da_instrutora=True)]

    assert historico.tem_nova_para(dela, instrutora=False) is True
    assert historico.tem_nova_para(dela, instrutora=True) is False
    assert historico.tem_nova_para([msg(1, da_instrutora=True, lida=True)], False) is False
