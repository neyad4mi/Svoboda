"""Запуск внешнего процесса через QProcess с построчным выводом."""

from .qt import QObject, QProcess, Signal

from ..shell import ANSI


class Task(QObject):
    line = Signal(str)
    done = Signal(int)
    partial = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.p = None
        self.buf = ""

    def running(self):
        return self.p is not None

    def start(self, argv):
        self.buf = ""
        self.p = QProcess(self)
        self.p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.p.readyReadStandardOutput.connect(self._read)
        self.p.finished.connect(self._fin)
        self.p.errorOccurred.connect(self._err)
        self.p.start(argv[0], argv[1:])

    def _read(self):
        if self.p is None:
            return
        data = bytes(self.p.readAllStandardOutput()).decode("utf-8", "replace")
        self.buf += data
        if len(self.buf) > 1_000_000:       # защита от гигантской строки без переводов строки
            self.buf = self.buf[-65536:]
        *lines, self.buf = self.buf.split("\n")
        for ln in lines:
            seg = [x for x in ln.split("\r") if x.strip()]
            ln = ANSI.sub("", seg[-1] if seg else "").rstrip()
            if ln:
                self.line.emit(ln)
        if "\r" in self.buf:       # строка прогресса, перерисовываемая на месте — только в статус-бар
            seg = [x for x in self.buf.split("\r") if x.strip()]
            if seg:
                self.partial.emit(ANSI.sub("", seg[-1]).strip())

    def _fin(self, code, _status):
        if self.p is None:                 # ошибка запуска уже обработана в _err
            return
        self._read()
        seg = [x for x in self.buf.split("\r") if x.strip()]
        if seg:
            self.line.emit(ANSI.sub("", seg[-1]).strip())
        self.p = None
        self.done.emit(code)

    def _err(self, err):
        if err == QProcess.ProcessError.FailedToStart and self.p is not None:
            self.line.emit("Не удалось запустить процесс (установлен ли pkexec/polkit?)")
            self.p = None
            self.done.emit(127)
