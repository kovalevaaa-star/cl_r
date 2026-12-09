"""Test the batch processing contract without a QGIS installation."""

from pathlib import Path
from unittest.mock import call

import pytest


@pytest.mark.parametrize("show_results", [True, False])
def test_clip_then_reproject_each_shp(params, gis, show_results):
    params["show_results"] = show_results
    feedback = gis["feedback"]
    steps = gis["steps"].return_value
    old_layer = gis["layers"]["roads_gsk2011"]
    output = Path(params["output_folder"])
    old_layer.source.return_value = str(output / "roads_gsk2011.gpkg") + "|layername=roads"
    gis["project"].mapLayers.return_value = {"old": old_layer}

    assert gis["processor"].process(params, feedback=feedback) == 2
    assert output.is_dir()
    gis["steps"].assert_called_once_with(5, feedback)
    assert steps.setCurrentStep.call_args_list == [call(1), call(2), call(3), call(4)]
    assert gis["run"].call_args_list == [
        call(
            "native:saveselectedfeatures",
            {"INPUT": gis["boundary"], "OUTPUT": "TEMPORARY_OUTPUT"},
            feedback=steps,
        ),
        *[
            operation
            for source, name in (("buildings.SHP", "buildings"), ("roads.shp", "roads"))
            for operation in (
                call(
                    "native:clip",
                    {
                        "INPUT": gis["layers"][source],
                        "OVERLAY": "native:saveselectedfeatures-output",
                        "OUTPUT": "TEMPORARY_OUTPUT",
                    },
                    feedback=steps,
                ),
                call(
                    "native:reprojectlayer",
                    {
                        "INPUT": "native:clip-output",
                        "TARGET_CRS": gis["target_crs"],
                        "OUTPUT": str(output / f"{name}_gsk2011.gpkg"),
                    },
                    feedback=steps,
                ),
            )
        ],
    ]
    gis["project"].removeMapLayers.assert_called_once_with(["old"])
    assert gis["project"].addMapLayer.call_count == (2 if show_results else 0)
    assert feedback.setProgress.call_args == call(100)


def test_processing_failure_does_not_report_completion(params, gis):
    gis["run"].side_effect = [{"OUTPUT": "selected"}, RuntimeError("clip failed")]

    with pytest.raises(RuntimeError, match="clip failed"):
        gis["processor"].process(params)

    gis["feedback"].setProgress.assert_not_called()
    gis["project"].addMapLayer.assert_not_called()


def test_invalid_output_layer_is_reported(params, gis):
    gis["layers"]["buildings_gsk2011"].isValid.return_value = False

    with pytest.raises(RuntimeError, match="Не удалось открыть итоговый слой"):
        gis["processor"].process(params)

    gis["project"].addMapLayer.assert_not_called()
