from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtGui import QIcon
from .dialog import CMDialog
import os

class CMChangeDetector:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dlg = None

    def initGui(self):
        icon_path = os.path.join(os.path.dirname(__file__), "icon.png")

        self.action = QAction(QIcon(icon_path), "CM Change Detector", self.iface.mainWindow())
        self.action.triggered.connect(self.run)

        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu("&CM Change Detector", self.action)

    def unload(self):
        self.iface.removeToolBarIcon(self.action)
        self.iface.removePluginMenu("&CM Change Detector", self.action)

    def run(self):
        if not self.dlg:
            self.dlg = CMDialog(self.iface)

        self.dlg.show()
        self.dlg.raise_()
        self.dlg.activateWindow()