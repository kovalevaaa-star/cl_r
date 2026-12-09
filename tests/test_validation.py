"""Test form input validation independently of QGIS and Qt."""

from pathlib import Path

import pytest


def test_valid_layer_is_loaded_and_one_feature_is_selected(params, gis):
    boundary, layers, crs = gis["processor"].validate(params)

    assert boundary is gis["boundary"]
    assert layers == [gis["layers"]["buildings.SHP"], gis["layers"]["roads.shp"]]
    assert crs is gis["target_crs"]
    gis["load"].assert_any_call(params["adm_file"], "administrative_boundary", "ogr")
    boundary.selectByExpression.assert_called_once_with("\"ref\" = 'RU-NVS'")
    assert not Path(params["output_folder"]).exists()


@pytest.mark.parametrize(
    ("count", "message"),
    [(0, "территория не найдена"), (3, "найдено объектов: 3")],
)
def test_filter_requires_exactly_one_match(params, gis, count, message):
    gis["boundary"].selectedFeatureCount.return_value = count
    with pytest.raises(ValueError, match=message):
        gis["processor"].validate(params)


@pytest.mark.parametrize(
    ("state", "message"),
    [
        ("invalid_layer", "Не удалось открыть файл административных границ"),
        ("geometry", "должен быть полигональным"),
        ("boundary_crs", "не задана корректная CRS"),
        ("field", "нет поля"),
        ("source_crs", "должна совпадать"),
        ("invalid_source", "Не удалось открыть SHP-файл"),
    ],
)
def test_invalid_layers_are_rejected(params, gis, state, message, mocker):
    boundary = gis["boundary"]
    source = gis["layers"]["roads.shp"]
    if state == "invalid_layer":
        boundary.isValid.return_value = False
    elif state == "geometry":
        boundary.geometryType.return_value = 0
    elif state == "boundary_crs":
        gis["source_crs"].isValid.return_value = False
    elif state == "field":
        boundary.fields.return_value = []
    elif state == "source_crs":
        source.crs.return_value = mocker.Mock()
    else:
        source.isValid.return_value = False
    with pytest.raises(ValueError, match=message):
        gis["processor"].validate(params)


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("field_value", " ", "непустое значение фильтра"),
        ("epsg_text", "", "обязательные поля"),
        ("osm_folder", "missing", "Папка с исходными данными не существует"),
        ("adm_file", "missing.shp", "Файл административных границ не найден"),
    ],
)
def test_invalid_form_values(params, gis, key, value, message):
    params[key] = value
    with pytest.raises(ValueError, match=message):
        gis["processor"].validate(params)


def test_source_directory_must_contain_shp(params, gis, tmp_path):
    params["osm_folder"] = str(tmp_path)
    Path(params["adm_file"]).unlink()
    with pytest.raises(ValueError, match="нет SHP-файлов"):
        gis["processor"].validate(params)


def test_output_path_must_be_a_directory(params, gis):
    params["output_folder"] = params["adm_file"]
    with pytest.raises(ValueError, match="файл вместо папки"):
        gis["processor"].validate(params)


def test_output_directory_must_be_writable(params, gis, plugin_modules, mocker):
    mocker.patch.object(
        plugin_modules["processor"], "TemporaryFile", side_effect=PermissionError("read only")
    )
    with pytest.raises(ValueError, match="недоступна для записи"):
        gis["processor"].validate(params)


def test_valid_epsg_resolves_crs(gis, plugin_modules):
    assert plugin_modules["validators"].validate_epsg("3857") is gis["target_crs"]
    gis["resolve_epsg"].assert_called_once_with(3857)


@pytest.mark.parametrize(
    ("text", "message"),
    [("", "целым числом"), ("abc", "целым числом"), ("2147483648", "некорректный EPSG")],
)
def test_bad_epsg_does_not_reach_qgis(gis, plugin_modules, text, message):
    with pytest.raises(ValueError, match=message):
        plugin_modules["validators"].validate_epsg(text)
    gis["resolve_epsg"].assert_not_called()


def test_epsg_must_resolve_to_valid_crs(gis, plugin_modules):
    gis["target_crs"].isValid.return_value = False
    with pytest.raises(ValueError, match="некорректный EPSG"):
        plugin_modules["validators"].validate_epsg("999999")
