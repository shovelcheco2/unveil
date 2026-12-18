import logging
import threading

from gi.repository import GLib

from unveil.core.fileinfo import PreviewError, translate

log = logging.getLogger(__name__)


def run(job, cancellable, callback):
    """Runs job(cancellable) in a thread and delivers (result, error) on the main loop."""

    def deliver(result, error):
        if not (cancellable and cancellable.is_cancelled()):
            callback(result, error)
        return GLib.SOURCE_REMOVE

    def work():
        try:
            result, error = job(cancellable), None
        except PreviewError as e:
            result, error = None, e
        except GLib.Error as e:
            result, error = None, translate(e)
        except Exception as e:
            log.exception("falha ao preparar a prévia")
            result, error = None, PreviewError(f"Não foi possível ler o arquivo ({e}).")
        GLib.idle_add(deliver, result, error)

    threading.Thread(target=work, daemon=True).start()


def check(cancellable):
    if cancellable and cancellable.is_cancelled():
        raise PreviewError("Cancelado.")
