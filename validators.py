"""Validation shared by the QGIS form and geoprocessing."""

from qgis.core import QgsCoordinateReferenceSystem


class InputValidationError(ValueError):
    """Report input that the user can correct before processing."""


def validate_epsg(text: str) -> QgsCoordinateReferenceSystem:
    """Resolve the target CRS from an EPSG code.

    Args:
        text: EPSG code entered by the user.

    Returns:
        Valid QGIS coordinate reference system for the code.

    Raises:
        InputValidationError: The code is empty, non-integer, or unknown to QGIS.
    """
    try:
        epsg = int(text)
    except ValueError as error:
        raise InputValidationError("EPSG-код должен быть целым числом.") from error

    if not 0 < epsg <= 2_147_483_647:
        raise InputValidationError("Указан некорректный EPSG-код.")
    crs = QgsCoordinateReferenceSystem.fromEpsgId(epsg)
    if not crs.isValid():
        raise InputValidationError("Указан некорректный EPSG-код.")
    return crs
