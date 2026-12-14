import importlib.util
import sys

from qgis.PyQt.QtCore import QCoreApplication, QTranslator
from qgis.testing import start_app
from teksi_wastewater.interlis.gui import interlis_export_settings_dialog
from teksi_wastewater.interlis.processing_algs import extractlabels_interlis

start_app()


SCALE_LABELS = {
    "Leitungskataster": "Cadastre des conduites",
    "Werkplan 1:250": "Plan d'ouvrage 1:250",
    "Werkplan 1:500": "Plan d'ouvrage 1:500",
    "Uebersichtsplan 1:10000": "Plan d'ensemble 1:10000",
    "Uebersichtsplan 1:5000": "Plan d'ensemble 1:5000",
    "Uebersichtsplan 1:2000": "Plan d'ensemble 1:2000",
}


class ScaleTranslator(QTranslator):
    def isEmpty(self):
        return False

    def translate(self, context, source_text, disambiguation=None, n=-1):
        if context == "@default":
            return SCALE_LABELS.get(source_text)
        return None


def test_interlis_scale_labels_use_catalog_context(monkeypatch):
    translator = ScaleTranslator()
    QCoreApplication.installTranslator(translator)
    try:
        assert (
            QCoreApplication.translate("@default", "Leitungskataster")
            == SCALE_LABELS["Leitungskataster"]
        )

        # Import a fresh module after installing the translator, without
        # reloading the module used by other QGIS tests.
        name = f"{extractlabels_interlis.__package__}._test_extractlabels_interlis"
        spec = importlib.util.spec_from_file_location(name, extractlabels_interlis.__file__)
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
        algorithm = module.ExtractlabelsInterlisAlgorithm
        scales = algorithm.AVAILABLE_SCALES
        assert [label for _, label, _ in scales] == list(SCALE_LABELS.values())
        assert [scale for _, _, scale in scales] == [1000, 250, 500, 10000, 5000, 2000]
        assert [key for key, _, _ in scales] == [
            "Leitungskataster",
            "Werkplan.250",
            "Werkplan.500",
            "Uebersichtsplan.UeP10",
            "Uebersichtsplan.UeP5",
            "Uebersichtsplan.UeP2",
        ]

        monkeypatch.setattr(
            interlis_export_settings_dialog, "ExtractlabelsInterlisAlgorithm", algorithm
        )
        dialog = interlis_export_settings_dialog.InterlisExportSettingsDialog(None)
        assert list(dialog.scale_checkboxes) == [key for key, _, _ in scales]
        assert [box.text() for box in dialog.scale_checkboxes.values()] == [
            f"{label} [1:{scale}]" for _, label, scale in scales
        ]
        dialog.deleteLater()
    finally:
        QCoreApplication.removeTranslator(translator)
