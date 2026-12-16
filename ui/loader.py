"""Loads map data off the interface thread so the window stays responsive."""

from __future__ import annotations

import threading

from PyQt6.QtCore import QObject, pyqtSignal

from core.data_manager import RoadNetwork, load_buildings, load_graph


class MapLoader(QObject):
    loaded = pyqtSignal(object, object, str)  # network, buildings or None, warning
    failed = pyqtSignal(str)

    def start(self, place: str) -> None:
        # A daemon thread lets the application quit in the middle of a download.
        threading.Thread(target=self._run, args=(place,), daemon=True).start()

    def _run(self, place: str) -> None:
        try:
            network = RoadNetwork(load_graph(place))
        except Exception as exc:
            self.failed.emit(str(exc))
            return

        buildings, warning = None, ""
        try:
            buildings = load_buildings(place)
        except Exception as exc:  # the map is still usable without buildings
            warning = f"Bina verisi yüklenemedi: {exc}"
        self.loaded.emit(network, buildings, warning)
