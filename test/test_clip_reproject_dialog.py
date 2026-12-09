# coding=utf-8
"""Dialog test.

.. note:: This program is free software; you can redistribute it and/or modify
     it under the terms of the GNU General Public License as published by
     the Free Software Foundation; either version 2 of the License, or
     (at your option) any later version.

"""

__author__ = "kalmykovstepan4@gmail.com"
__date__ = "2026-09-28"
__copyright__ = "Copyright 2026, KalmikovStepan"

import os
import tempfile
import unittest
from unittest import mock

from osgeo import ogr, osr
from qgis.core import Qgis
from qgis.PyQt.QtWidgets import QDialog, QDialogButtonBox, QMessageBox

from ..clip_reproject_dialog import ClipReprojectDialog
from .utilities import get_qgis_app

QGIS_APP = get_qgis_app()

if Qgis.QGIS_VERSION_INT >= 40000:
    OK_BUTTON = QDialogButtonBox.StandardButton.Ok
    CANCEL_BUTTON = QDialogButtonBox.StandardButton.Cancel
    ACCEPTED = QDialog.DialogCode.Accepted
    REJECTED = QDialog.DialogCode.Rejected
else:
    OK_BUTTON = QDialogButtonBox.Ok
    CANCEL_BUTTON = QDialogButtonBox.Cancel
    ACCEPTED = QDialog.Accepted
    REJECTED = QDialog.Rejected


class ClipReprojectDialogTest(unittest.TestCase):
    """Test dialog works."""

    def setUp(self):
        """Runs before each test."""
        self.dialog = ClipReprojectDialog(None)
        self.tmp = tempfile.TemporaryDirectory()
        self.osm_dir = os.path.join(self.tmp.name, "osm")
        os.makedirs(self.osm_dir)
        self.osm_file = os.path.join(self.osm_dir, "roads.shp")
        self.adm_file = os.path.join(self.tmp.name, "boundary.shp")
        self.write_shapefile(self.osm_file, ogr.wkbPoint)
        self.write_shapefile(
            self.adm_file, ogr.wkbPolygon, names=("Region", "Duplicate", "Duplicate")
        )
        patcher = mock.patch.object(QMessageBox, "warning")
        self.warning = patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        """Runs after each test."""
        self.dialog = None
        self.tmp.cleanup()

    def write_shapefile(self, path, geometry_type, *, epsg=4326, names=("Region",)):
        crs = osr.SpatialReference()
        crs.ImportFromEPSG(epsg)
        driver = ogr.GetDriverByName("ESRI Shapefile")
        dataset = driver.CreateDataSource(path)
        layer = dataset.CreateLayer("fixture", crs, geometry_type)
        layer.CreateField(ogr.FieldDefn("name", ogr.OFTString))
        wkt = (
            "POLYGON ((0 0, 0 2, 2 2, 2 0, 0 0))"
            if geometry_type == ogr.wkbPolygon
            else "POINT (1 1)"
        )
        for name in names:
            feature = ogr.Feature(layer.GetLayerDefn())
            feature.SetField("name", name)
            feature.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
            self.assertEqual(layer.CreateFeature(feature), ogr.OGRERR_NONE)

    def fill_valid_inputs(self):
        """Fill the dialog with values that pass validation."""
        self.dialog.osm_path.setFilePath(self.osm_dir)
        self.dialog.adm_shp.setFilePath(self.adm_file)
        self.dialog.field_name.setText("name")
        self.dialog.field_value.setText("Region")
        self.dialog.epsg_code.setText("4326")
        self.dialog.result_path.setFilePath(os.path.join(self.tmp.name, "out"))

    def test_dialog_ok(self):
        """Test we can click OK when the input is valid."""
        self.fill_valid_inputs()
        self.assertTrue(self.dialog.button_box.button(OK_BUTTON).isEnabled())
        self.dialog.button_box.button(OK_BUTTON).click()
        self.assertEqual(self.dialog.result(), ACCEPTED)
        self.warning.assert_not_called()

    def test_dialog_ok_empty_input(self):
        """Test OK stays disabled and the form explains the error."""
        ok = self.dialog.button_box.button(OK_BUTTON)
        self.assertFalse(ok.isEnabled())
        self.assertTrue(self.dialog.validation_message.text())
        ok.click()
        self.assertNotEqual(self.dialog.result(), ACCEPTED)
        self.warning.assert_not_called()

    def test_validate_epsg(self):
        """Test a non-numeric EPSG code is rejected."""
        self.fill_valid_inputs()
        self.dialog.epsg_code.setText("abc")
        self.assertEqual(self.dialog.validate_inputs(), "EPSG-код должен быть целым числом.")

    def test_validate_filter_pair(self):
        """Test the filter needs both a field and a value."""
        self.fill_valid_inputs()
        self.dialog.field_value.clear()
        self.assertFalse(self.dialog.button_box.button(OK_BUTTON).isEnabled())

    def test_validate_filter_requires_exactly_one_match(self):
        self.fill_valid_inputs()
        for value in ("Unknown", "Duplicate"):
            with self.subTest(value=value):
                self.dialog.field_value.setText(value)
                self.assertFalse(self.dialog.button_box.button(OK_BUTTON).isEnabled())
        self.dialog.field_value.setText("Region")
        self.assertTrue(self.dialog.button_box.button(OK_BUTTON).isEnabled())

    def test_validate_all_source_crs(self):
        self.fill_valid_inputs()
        path = os.path.join(self.osm_dir, "different_crs.shp")
        self.write_shapefile(path, ogr.wkbPoint, epsg=3857)
        self.dialog.update_validation()
        self.assertIn("CRS", self.dialog.validation_message.text())
        self.assertFalse(self.dialog.button_box.button(OK_BUTTON).isEnabled())

    def test_map_checkbox(self):
        self.assertTrue(self.dialog.parameters()["show_results"])
        self.dialog.show_results.setChecked(False)
        self.assertFalse(self.dialog.parameters()["show_results"])

    def test_dialog_cancel(self):
        """Test we can click cancel."""
        self.dialog.button_box.button(CANCEL_BUTTON).click()
        self.assertEqual(self.dialog.result(), REJECTED)


if __name__ == "__main__":
    suite = unittest.makeSuite(ClipReprojectDialogTest)
    runner = unittest.TextTestRunner(verbosity=2)
    runner.run(suite)
