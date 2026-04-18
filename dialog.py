import os, tempfile, math
import numpy as np
from osgeo import gdal, osr

from qgis.PyQt import uic
from qgis.PyQt.QtWidgets import QDialog, QMessageBox, QFileDialog
from qgis.core import (
    QgsProject, QgsRasterLayer,
    QgsCoordinateReferenceSystem, QgsCoordinateTransform
)

from .raster_engine import process_images

FORM_CLASS, _ = uic.loadUiType(
    os.path.join(os.path.dirname(__file__), 'dialog.ui')
)


class CMDialog(QDialog, FORM_CLASS):
    def __init__(self, iface):
        super().__init__()
        self.setupUi(self)
        self.iface = iface

        # ★ ここが重要（Combo置換）
        self.layerA = self._replace_combo(self.layerA)
        self.layerB = self._replace_combo(self.layerB)

        self.canvasA = None
        self.canvasB = None
        self.extentA = None

        self.btnCaptureA.clicked.connect(lambda: self.capture("A"))
        self.btnCaptureB.clicked.connect(lambda: self.capture("B"))
        self.btnBrowse.clicked.connect(self.select_output_dir)
        self.runButton.clicked.connect(self.run_process)

    # -----------------------------
    # Combo置換（重要）
    # -----------------------------
    def _replace_combo(self, widget):
        from qgis.gui import QgsMapLayerComboBox
        from qgis.core import QgsMapLayerProxyModel

        parent = widget.parent()
        geom = widget.geometry()

        widget.deleteLater()

        combo = QgsMapLayerComboBox(parent)
        combo.setGeometry(geom)
        combo.setFilters(QgsMapLayerProxyModel.RasterLayer)

        return combo

    # -----------------------------
    # 出力フォルダ選択
    # -----------------------------
    def select_output_dir(self):
        folder = QFileDialog.getExistingDirectory(self, "保存先フォルダ選択")
        if folder:
            self.outputDir.setText(folder)

    # -----------------------------
    # キャプチャ（歪み完全対策版）
    # -----------------------------
    def capture(self, tag):
        from qgis.core import QgsMapSettings, QgsMapRendererParallelJob
        from qgis.PyQt.QtCore import QSize

        canvas = self.iface.mapCanvas()

        src_crs = canvas.mapSettings().destinationCrs()
        dst_crs = QgsCoordinateReferenceSystem("EPSG:3857")

        extent = canvas.extent()

        # ★ CRS変換（これが歪みの本質対策）
        transform = QgsCoordinateTransform(src_crs, dst_crs, QgsProject.instance())
        extent = transform.transformBoundingBox(extent)

        if tag == "A":
            self.extentA = extent
        else:
            if self.extentA is None:
                QMessageBox.warning(self, "Error", "先にAをキャプチャしてください")
                return
            extent = self.extentA

        xmin, xmax = extent.xMinimum(), extent.xMaximum()
        ymin, ymax = extent.yMinimum(), extent.yMaximum()

        width = 1024
        height = int(width * (ymax - ymin) / (xmax - xmin))

        settings = QgsMapSettings()
        settings.setLayers(canvas.layers())

        # ★ これが超重要（描画も3857）
        settings.setDestinationCrs(dst_crs)

        settings.setExtent(extent)
        settings.setOutputSize(QSize(width, height))

        job = QgsMapRendererParallelJob(settings)
        job.start()
        job.waitForFinished()

        img = job.renderedImage()

        ptr = img.bits()
        ptr.setsize(img.byteCount())
        arr = np.array(ptr).reshape(height, width, 4)
        rgb = arr[:, :, :3]

        gt = (xmin, (xmax - xmin)/width, 0, ymax, 0, -(ymax - ymin)/height)

        path = os.path.join(tempfile.gettempdir(), f"canvas_{tag}.tif")

        driver = gdal.GetDriverByName("GTiff")
        ds = driver.Create(path, width, height, 3, gdal.GDT_Byte)

        ds.SetGeoTransform(gt)

        srs = osr.SpatialReference()
        srs.ImportFromEPSG(3857)
        ds.SetProjection(srs.ExportToWkt())

        for i in range(3):
            ds.GetRasterBand(i+1).WriteArray(rgb[:, :, i])

        ds = None

        if tag == "A":
            self.canvasA = path
        else:
            self.canvasB = path

    # -----------------------------
    # 入力取得
    # -----------------------------
    def get_input(self, is_canvas, combo, tag):
        if is_canvas:
            return self.canvasA if tag == "A" else self.canvasB
        else:
            layer = combo.currentLayer()
            return layer.source() if layer else None

    # -----------------------------
    # 実行
    # -----------------------------
    def run_process(self):
        try:
            outdir = self.outputDir.text()

            if not outdir:
                QMessageBox.warning(self, "Error", "保存先を指定してください")
                return

            A = self.get_input(self.aCanvas.isChecked(), self.layerA, "A")
            B = self.get_input(self.bCanvas.isChecked(), self.layerB, "B")

            if not A or not B:
                QMessageBox.warning(self, "Error", "入力が不足しています")
                return

            outputs = {
                "cm": self.chkCM.isChecked(),
                "diff": self.chkDiff.isChecked()
            }

            result = process_images(A, B, outputs, outdir)

            for name, path in result.items():
                layer = QgsRasterLayer(path, name)
                QgsProject.instance().addMapLayer(layer)

        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))