def classFactory(iface):
    from .main_plugin import CMChangeDetector
    return CMChangeDetector(iface)