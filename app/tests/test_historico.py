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


# Recarregar depois de uma queda


def m(numero):
    return {"id": numero}


def test_atualizar_junta_quando_as_paginas_se_encontram():
    pagina = {"mensagens": [m(2), m(3)], "tem_mais": True}

    assert historico.atualizar([m(1), m(2)], False, pagina) == ([m(1), m(2), m(3)], False)


def test_atualizar_recomeca_se_ficou_um_buraco():
    """Ficou fora enquanto a turma mandou dezenas: juntar esconderia as do meio."""
    pagina = {"mensagens": [m(50), m(51)], "tem_mais": True}

    assert historico.atualizar([m(1), m(2)], False, pagina) == ([m(50), m(51)], True)


def test_atualizar_nao_perde_a_que_chegou_ao_vivo_antes_da_pagina():
    pagina = {"mensagens": [m(1), m(2)], "tem_mais": True}

    assert historico.atualizar([m(3)], False, pagina) == ([m(1), m(2), m(3)], True)
