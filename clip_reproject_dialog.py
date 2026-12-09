# -*- coding: utf-8 -*-
"""Dialog and input validation for the Clip Reproject QGIS plugin."""

import os
import traceback

from qgis.core import Qgis
from qgis.PyQt import QtWidgets, uic

from .error_handling import execute_with_feedback, log_message
from .processor import Processor
from .validators import InputValidationError

FORM_CLASS, _ = uic.loadUiType(
    os.path.join(os.path.dirname(__file__), "clip_reproject_dialog_base.ui"),
    from_imports=True,
    import_from="clip_reproject",
)


class ClipReprojectDialog(QtWidgets.QDialog, FORM_CLASS):
    """Dialog that checks user input before accepting the form."""

    def __init__(self, parent=None):
        """Set up the dialog and connect input changes to validation.

        Args:
            parent: Optional parent Qt widget.
        """
        super().__init__(parent)
        self.setupUi(self)
        for widget in (self.osm_path, self.adm_shp, self.result_path):
            widget.fileChanged.connect(self.update_validation)
        for widget in (self.field_name, self.field_value, self.epsg_code):
            widget.textChanged.connect(self.update_validation)
        self.update_validation()

    def parameters(self):
        """Read the processing options from the form.

        Returns:
            A dictionary with normalized input text and the map display flag.
        """
        return {
            "osm_folder": self.osm_path.filePath().strip(),
            "adm_file": self.adm_shp.filePath().strip(),
            "field_name": self.field_name.text().strip(),
            "field_value": self.field_value.text().strip(),
            "epsg_text": self.epsg_code.text().strip(),
            "output_folder": self.result_path.filePath().strip(),
            "show_results": self.show_results.isChecked(),
        }

    def validate_inputs(self):
        """Validate the current values for display in the form.

        Returns:
            The first error message, or an empty string for valid input.
        """
        try:
            Processor.validate(self.parameters())
        except InputValidationError as error:
            return str(error)
        except Exception:
            log_message(traceback.format_exc(), Qgis.Critical)
            return "Не удалось проверить данные. Подробности в журнале Clip Reproject."
        return ""

    def update_validation(self):
        """Show the current issue and enable OK only for valid input."""
        error = self.validate_inputs()
        self.validation_message.setText(error)
        self.button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setEnabled(not error)

    def accept(self):
        """Recheck the values and close the dialog only when they are valid."""
        validated = execute_with_feedback(self, Processor.validate, self.parameters(), report=False)
        if validated is not None:
            super().accept()
        else:
            self.update_validation()

    def showEvent(self, event):
        """Revalidate input paths when the form becomes visible.

        Args:
            event: Qt show event.
        """
        super().showEvent(event)
        self.update_validation()
