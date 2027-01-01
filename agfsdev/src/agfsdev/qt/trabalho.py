"""Tarefas longas em segundo plano, sem travar a janela."""
from __future__ import annotations
from PySide6.QtCore import QObject, QThread, Signal, Qt
from PySide6.QtWidgets import QProgressDialog, QWidget


class _Executor(QObject):
    terminou = Signal(object)
    falhou = Signal(str)
    progresso = Signal(int, str)

    def __init__(self, funcao, args, kwargs, com_progresso):
        super().__init__()
        self.funcao, self.args, self.kwargs, self.com_progresso = funcao, args, kwargs, com_progresso

    def rodar(self):
        """Executa a função e devolve resultado ou erro por sinal."""
        try:
            if self.com_progresso:
                self.kwargs["progresso"] = lambda pct, msg="": self.progresso.emit(int(pct), msg)
            self.terminou.emit(self.funcao(*self.args, **self.kwargs))
        except Exception as e:      # o erro volta para a tela, não derruba o programa
            self.falhou.emit(f"{type(e).__name__}: {e}")


class Tarefa(QObject):
    """Roda `funcao(*args)` em outra thread.

    Se a função tiver o parâmetro `progresso`, ele recebe progresso(percentual, mensagem) para atualizar a barra."""
    concluida = Signal(object)
    erro = Signal(str)
    progresso = Signal(int, str)

    def __init__(self, funcao, *args, com_progresso: bool = False, **kwargs):
        super().__init__()
        self._thread = QThread()
        self._exec = _Executor(funcao, args, kwargs, com_progresso)
        self._exec.moveToThread(self._thread)
        self._thread.started.connect(self._exec.rodar)
        self._exec.terminou.connect(self._fim_ok)
        self._exec.falhou.connect(self._fim_erro)
        self._exec.progresso.connect(self.progresso)

    def iniciar(self):
        """Começa a executar em segundo plano."""
        self._thread.start()
        return self

    def _encerrar(self):
        self._thread.quit()
        self._thread.wait(5000)

    def _fim_ok(self, r):
        self._encerrar()
        self.concluida.emit(r)

    def _fim_erro(self, m):
        self._encerrar()
        self.erro.emit(m)


def executar_em_segundo_plano(funcao, *args, ao_concluir=None, ao_falhar=None, com_progresso: bool = False,
                              parent: QWidget | None = None, titulo: str = "Processando...", **kwargs) -> Tarefa:
    """Atalho: roda a função em segundo plano, mostra uma barra de progresso e chama ao_concluir(resultado) ou ao_falhar(mensagem)."""
    t = Tarefa(funcao, *args, com_progresso=com_progresso, **kwargs)
    dlg = None
    if parent is not None:
        dlg = QProgressDialog(titulo, None, 0, 100 if com_progresso else 0, parent)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(300)
        t.progresso.connect(lambda p, m: (dlg.setValue(p), m and dlg.setLabelText(m)))
    def fechar():
        if dlg is not None:
            dlg.close()
    t.concluida.connect(lambda r: (fechar(), ao_concluir and ao_concluir(r)))
    t.erro.connect(lambda m: (fechar(), ao_falhar and ao_falhar(m)))
    t._ref = t          # evita que o coletor de lixo apague a tarefa em andamento
    t.concluida.connect(lambda _: setattr(t, "_ref", None))
    t.erro.connect(lambda _: setattr(t, "_ref", None))
    return t.iniciar()
