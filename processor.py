"""Geoprocessing operations for the Clip Reproject QGIS plugin."""

import os
from tempfile import TemporaryDirectory, TemporaryFile

import processing
from qgis.core import (
    QgsExpression,
    QgsProcessingFeedback,
    QgsProcessingMultiStepFeedback,
    QgsProject,
    QgsVectorLayer,
    QgsWkbTypes,
)

from .validators import InputValidationError, validate_epsg


class Processor:
    """Process shapefiles independently of the plugin dialog."""

    @staticmethod
    def validate(params, *, create_output=False):
        """Check the inputs and prepare layers for processing.

        Args:
            params: Form values with source paths, filter, target EPSG and output path.
            create_output: Create the output directory before probing write access.

        Returns:
            The boundary layer with one feature selected, source layers and target CRS.

        Raises:
            InputValidationError: A path, layer, filter or CRS fails validation.
        """
        osm_folder = params["osm_folder"]
        adm_file = params["adm_file"]
        field_name = params["field_name"]
        field_value = params["field_value"]
        epsg_text = params["epsg_text"]
        output_folder = params["output_folder"]

        if not all((osm_folder, adm_file, epsg_text, output_folder)):
            raise InputValidationError("Заполните все обязательные поля.")
        if not field_name.strip() or not field_value.strip():
            raise InputValidationError("Укажите поле и непустое значение фильтра территории.")
        if not os.path.isdir(osm_folder):
            raise InputValidationError("Папка с исходными данными не существует.")
        try:
            with os.scandir(osm_folder) as entries:
                shapefiles = sorted(
                    entry.path
                    for entry in entries
                    if entry.name.lower().endswith(".shp") and entry.is_file()
                )
        except OSError as error:
            raise InputValidationError("Не удалось прочитать папку с исходными данными.") from error
        if not shapefiles:
            raise InputValidationError("В папке с исходными данными нет SHP-файлов.")

        if not os.path.isfile(adm_file):
            raise InputValidationError("Файл административных границ не найден.")

        target_crs = validate_epsg(epsg_text)

        adm_layer = QgsVectorLayer(adm_file, "administrative_boundary", "ogr")
        if not adm_layer.isValid():
            raise InputValidationError("Не удалось открыть файл административных границ.")
        if adm_layer.geometryType() != QgsWkbTypes.PolygonGeometry:
            raise InputValidationError("Слой административных границ должен быть полигональным.")

        boundary_crs = adm_layer.crs()
        if not boundary_crs.isValid():
            raise InputValidationError("В слое административных границ не задана корректная CRS.")
        if field_name not in [field.name() for field in adm_layer.fields()]:
            raise InputValidationError(f"В слое границ нет поля «{field_name}».")
        field = QgsExpression.quotedColumnRef(field_name)
        value = QgsExpression.quotedString(field_value)
        adm_layer.selectByExpression(f"{field} = {value}")
        selected_count = adm_layer.selectedFeatureCount()
        if selected_count == 0:
            raise InputValidationError("По заданному значению территория не найдена.")
        if selected_count != 1:
            raise InputValidationError(
                f"По фильтру найдено объектов: {selected_count}. Выберите ровно один объект."
            )

        layers = []
        for path in shapefiles:
            name = os.path.basename(path)
            layer = QgsVectorLayer(path, name, "ogr")
            if not layer.isValid():
                raise InputValidationError(f"Не удалось открыть SHP-файл «{name}».")
            if not layer.crs().isValid() or layer.crs() != boundary_crs:
                raise InputValidationError(
                    f"CRS файла «{name}» должна совпадать с CRS слоя границ."
                )
            layers.append(layer)

        Processor._check_output_folder(output_folder, create_output)
        return adm_layer, layers, target_crs

    @staticmethod
    def _check_output_folder(path, create):
        directory = os.path.abspath(path)
        probe_directory = directory
        while not os.path.lexists(probe_directory):
            parent = os.path.dirname(probe_directory)
            if parent == probe_directory:
                raise InputValidationError("Диск или сетевой путь для результата недоступен.")
            probe_directory = parent
        if not os.path.isdir(probe_directory):
            raise InputValidationError("Путь результата указывает на файл вместо папки.")
        try:
            if create:
                os.makedirs(directory, exist_ok=True)
                probe_directory = directory
            elif probe_directory != directory:
                # Check that a subdirectory can be created without changing the requested path.
                with TemporaryDirectory(dir=probe_directory) as temporary_directory:
                    with TemporaryFile(dir=temporary_directory) as probe:
                        probe.write(b"\0")
                return
            # A real write also detects filesystem restrictions that os.access can miss.
            with TemporaryFile(dir=probe_directory) as probe:
                probe.write(b"\0")
        except OSError as error:
            raise InputValidationError(
                "Папка результата недоступна для записи или создания."
            ) from error

    @staticmethod
    def process(params, feedback=None):
        """Clip all input layers and reproject them to the target CRS.

        Args:
            params: Form values accepted by validate, plus the optional show_results flag.
            feedback: QGIS feedback receiving progress for the complete batch.

        Returns:
            Number of GeoPackage files written.

        Raises:
            InputValidationError: An input fails validation.
            QgsProcessingException: A QGIS processing algorithm fails.
            RuntimeError: An output cannot be loaded on the map.
        """
        adm_layer, layers, target_crs = Processor.validate(params, create_output=True)
        output_folder = params["output_folder"]
        show_results = params.get("show_results", True)
        if feedback is None:
            feedback = QgsProcessingFeedback()
        steps = QgsProcessingMultiStepFeedback(1 + 2 * len(layers), feedback)
        selected = processing.run(
            "native:saveselectedfeatures",
            {"INPUT": adm_layer, "OUTPUT": "TEMPORARY_OUTPUT"},
            feedback=steps,
        )["OUTPUT"]

        for index, layer in enumerate(layers):
            base_name = os.path.splitext(layer.name())[0]
            final_path = os.path.join(output_folder, f"{base_name}_gsk2011.gpkg")

            steps.setCurrentStep(1 + 2 * index)
            clipped = processing.run(
                "native:clip",
                {"INPUT": layer, "OVERLAY": selected, "OUTPUT": "TEMPORARY_OUTPUT"},
                feedback=steps,
            )["OUTPUT"]
            steps.setCurrentStep(2 + 2 * index)
            Processor._remove_project_layers(final_path)
            processing.run(
                "native:reprojectlayer",
                {"INPUT": clipped, "TARGET_CRS": target_crs, "OUTPUT": final_path},
                feedback=steps,
            )

            if show_results:
                result_layer = QgsVectorLayer(final_path, f"{base_name}_gsk2011", "ogr")
                if not result_layer.isValid():
                    raise RuntimeError(f"Не удалось открыть итоговый слой: {final_path}")
                QgsProject.instance().addMapLayer(result_layer)

        feedback.setProgress(100)
        return len(layers)

    @staticmethod
    def _remove_project_layers(path):
        """Remove project layers that read from ``path`` so the file can be overwritten.

        A layer from a previous run keeps the GeoPackage open, which blocks
        overwriting it (on Windows) and would add a duplicate layer to the project.
        """
        target = os.path.normcase(os.path.abspath(path))
        project = QgsProject.instance()
        layer_ids = [
            layer_id
            for layer_id, layer in project.mapLayers().items()
            if os.path.normcase(os.path.abspath(layer.source().split("|")[0])) == target
        ]
        if layer_ids:
            project.removeMapLayers(layer_ids)
