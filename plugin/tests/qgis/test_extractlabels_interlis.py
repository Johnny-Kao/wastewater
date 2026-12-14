from qgis.PyQt.QtCore import QCoreApplication
from qgis.testing import start_app
from teksi_wastewater.interlis.processing_algs.extractlabels_interlis import (
    ExtractlabelsInterlisAlgorithm,
)

start_app()


def test_extractlabels_algorithm_initialization():
    algorithm = ExtractlabelsInterlisAlgorithm()
    algorithm.initAlgorithm()

    source = "Output labels file"
    expected = QCoreApplication.translate("ExtractlabelsInterlisAlgorithm", source)
    assert algorithm.tr(source) == expected
    assert ExtractlabelsInterlisAlgorithm.tr(source) == expected
    assert algorithm.parameterDefinition(algorithm.OUTPUT).description() == expected
    scales = algorithm.parameterDefinition(algorithm.INPUT_SCALES)
    assert len(scales.options()) == len(algorithm.AVAILABLE_SCALES)
