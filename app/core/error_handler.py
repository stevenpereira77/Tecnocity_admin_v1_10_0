"""Global exception handling for user-facing and technical errors."""
from __future__ import annotations

import logging
import os
import sys

logger = logging.getLogger(__name__)
_SHOWING_ERROR_DIALOG = False


def install_exception_hook() -> None:
    def handle_exception(exc_type, exc_value, exc_traceback) -> None:
        global _SHOWING_ERROR_DIALOG
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        logger.critical("Excepción no controlada", exc_info=(exc_type, exc_value, exc_traceback))
        if not _SHOWING_ERROR_DIALOG and os.getenv("QT_QPA_PLATFORM") != "offscreen":
            _SHOWING_ERROR_DIALOG = True
            try:
                from PySide6.QtWidgets import QApplication, QMessageBox

                app = QApplication.instance()
                if app is not None:
                    QMessageBox.critical(
                        None,
                        "Error inesperado · Tecnocity Admin",
                        f"Ocurrió un error inesperado:\n\n{exc_value}\n\n"
                        "El detalle técnico fue guardado en la carpeta logs.",
                    )
            except Exception:
                pass
            finally:
                _SHOWING_ERROR_DIALOG = False
        if sys.stderr is not None:
            sys.__excepthook__(exc_type, exc_value, exc_traceback)

    sys.excepthook = handle_exception
