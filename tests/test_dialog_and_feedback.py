"""Verify that form and plugin feedback reach the user-facing interface."""

import pytest


@pytest.fixture
def dialog(params, plugin_modules, mocker):
    module = plugin_modules["clip_reproject_dialog"]
    validate = mocker.patch.object(module.Processor, "validate")
    form = module.ClipReprojectDialog()
    form.osm_path.filePath.return_value = f" {params['osm_folder']} "
    form.adm_shp.filePath.return_value = params["adm_file"]
    form.field_name.text.return_value = " ref "
    form.field_value.text.return_value = " RU-NVS "
    form.epsg_code.text.return_value = " 3857 "
    form.result_path.filePath.return_value = params["output_folder"]
    form.show_results.isChecked.return_value = True
    return form, validate


def test_invalid_form_disables_ok_and_valid_form_can_be_accepted(
    dialog, params, plugin_modules, mocker
):
    form, validate = dialog
    warning = mocker.patch.object(plugin_modules["error_handling"].QMessageBox, "warning")
    validate.side_effect = plugin_modules["validators"].InputValidationError("Invalid input")
    form.showEvent(None)

    form.button_box.button.return_value.setEnabled.assert_called_with(False)
    form.validation_message.setText.assert_called_with("Invalid input")
    form.accept()
    warning.assert_called_once_with(form, "Ошибка данных", "Invalid input")
    assert not hasattr(form, "accepted")

    validate.side_effect = None
    form.update_validation()
    form.button_box.button.return_value.setEnabled.assert_called_with(True)
    form.accept()
    validate.assert_called_with(params)
    assert form.accepted


def test_unexpected_error_is_short_in_dialog_and_detailed_in_log(plugin_modules, mocker):
    module = plugin_modules["error_handling"]
    log = mocker.patch.object(module, "log_message")
    critical = mocker.patch.object(module.QMessageBox, "critical")
    operation = mocker.Mock(side_effect=RuntimeError("detailed failure"))
    feedback = mocker.Mock()

    assert module.execute_with_feedback(None, operation, {}, feedback=feedback) is None

    operation.assert_called_once_with({}, feedback=feedback)
    assert "Traceback" in log.call_args.args[0]
    assert "RuntimeError: detailed failure" in log.call_args.args[0]
    assert "detailed failure" not in critical.call_args.args[-1]


def test_plugin_displays_progress_and_cleans_up_message_bar(params, plugin_modules, mocker):
    module = plugin_modules["clip_reproject"]
    iface = mocker.Mock()
    plugin = module.ClipReproject(iface)
    form = mocker.patch.object(module, "ClipReprojectDialog").return_value
    form.exec_.return_value = True
    form.parameters.return_value = params
    feedback_factory = mocker.patch.object(module, "QgsProcessingFeedback")
    progress = mocker.patch.object(module, "QProgressBar").return_value
    done = mocker.patch.object(module.QMessageBox, "information")

    def process(values, feedback):
        assert values == params
        assert feedback is feedback_factory.return_value
        callback = feedback.progressChanged.connect.call_args.args[0]
        callback(49.8)
        callback(100)
        return 2

    mocker.patch.object(module.Processor, "process", side_effect=process)
    plugin.initGui()
    plugin.run()
    plugin.unload()

    bar = iface.messageBar.return_value
    bar.pushWidget.assert_called_once_with(bar.createMessage.return_value)
    bar.popWidget.assert_called_once_with(bar.createMessage.return_value)
    assert [entry.args[0] for entry in progress.setValue.call_args_list] == [0, 0, 49, 100]
    done.assert_called_once_with(form, "Готово", "Обработано слоёв: 2")
    iface.removeToolBarIcon.assert_called_once()
