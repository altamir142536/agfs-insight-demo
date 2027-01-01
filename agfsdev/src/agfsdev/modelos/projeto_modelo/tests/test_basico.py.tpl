import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_janela_abre(qtbot):
    from main import Principal
    j = Principal()
    qtbot.addWidget(j)
    assert j.windowTitle().startswith("{{NOME}}")


def test_validacao_do_formulario(qtbot):
    from main import Principal
    j = Principal(); qtbot.addWidget(j)
    assert not j.form.validar()                    # nome é obrigatório
    j.form.preencher({"nome": "Ana", "cpf": "52998224725", "email": "ana@x.com", "valor": "10,00"})
    assert j.form.validar()
