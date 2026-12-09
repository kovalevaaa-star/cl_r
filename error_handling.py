"""Error handling and logging for the QGIS plugin."""

import traceback

from qgis.core import Qgis, QgsMessageLog
from qgis.PyQt.QtWidgets import QMessageBox

from .validators import InputValidationError

LOG_TAG = "Clip Reproject"


def log_message(message, level=Qgis.Info):
    """Write a message to the QGIS log."""
    QgsMessageLog.logMessage(message, LOG_TAG, level=level)


def execute_with_feedback(parent, operation, params, *, feedback=None, report=True):
    """Execute processing with logging and user feedback."""
    if report:
        log_message("Начало обработки данных.")
    try:
        result = operation(params) if feedback is None else operation(params, feedback=feedback)
    except InputValidationError as error:
        log_message(traceback.format_exc(), Qgis.Warning)
        QMessageBox.warning(parent, "Ошибка данных", str(error))
        return None
    except Exception:
        log_message(traceback.format_exc(), Qgis.Critical)
        QMessageBox.critical(
            parent,
            "Ошибка обработки",
            "Не удалось выполнить операцию. Подробности в журнале Clip Reproject.",
        )
        return None

    if report:
        log_message("Обработка завершена.")
    return result
