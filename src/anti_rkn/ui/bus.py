"""Передача результатов из фоновых потоков в GUI-поток."""

import threading

from .qt import QObject, Signal


class Bus(QObject):
    """Сигнал, доставляющий (callback, результат) в поток Qt, где живёт объект."""
    fire = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.fire.connect(self._dispatch)

    def _dispatch(self, cb, res):
        if cb:
            cb(res)


_bus = None


def init_bus():
    """Создаёт шину. Вызывать один раз в GUI-потоке после создания QApplication."""
    global _bus
    _bus = Bus()
    return _bus


def run_async(fn, cb):
    """Выполняет fn() в фоновом потоке; cb(результат или исключение) вызывается в GUI-потоке."""
    if _bus is None:
        raise RuntimeError("init_bus() не вызван")

    def worker():
        try:
            r = fn()
        except Exception as e:  # исключение уходит в cb как результат
            r = e
        _bus.fire.emit(cb, r)
    threading.Thread(target=worker, daemon=True).start()
