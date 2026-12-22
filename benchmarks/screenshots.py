"""Screenshots of the real window for the report, taken offscreen with real mouse clicks.

    venv\\Scripts\\python -m benchmarks.screenshots

Saves docs/img/01_yukleniyor.png ... 10_analiz_greedy_heldkarp.png at 1280 x 800.
"""
import math
import os
import random
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QPA_FONTDIR"] = r"C:\Windows\Fonts"
out = str(Path(__file__).resolve().parent.parent / "docs" / "img")
os.makedirs(out, exist_ok=True)
sys.excepthook = lambda *a: (sys.__excepthook__(*a), os._exit(3))

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from core.algorithms import HEAVY, LIGHT
from ui.main_window import OperationWindow

app = QApplication([]); app.setStyle("Fusion")
w = OperationWindow(); w.show()
shot = lambda n: (QTest.qWait(200), w.grab().save(os.path.join(out, n + ".png")), print("saved", n))
QTest.qWait(300); shot("01_yukleniyor")
while w.network is None: QTest.qWait(50)
N, T, V = w.network, w.network.transformer, w.map_view
QTest.qWait(300); shot("02_harita")

def click(lat, lon): QTest.mouseClick(V.viewport(), Qt.MouseButton.LeftButton, pos=V.mapFromScene(*T.geo_to_screen(lat, lon)))
press = lambda b: QTest.mouseClick(b, Qt.MouseButton.LeftButton)
def say(t): print(t, "|", w.result_figure.text(), "|", w.result_detail.text().replace("\n", " / "))
def coords(): return [c for leg in w.route.legs for c in leg.coords]

a, b = T.screen_to_geo(T.width * .42, T.height * .30), T.screen_to_geo(T.width * .55, T.height * .72)
click(*a); click(*b); press(w.compute_button); say("route"); shot("03_tek_rota")

press(w.damage_buttons[HEAVY]); path = coords(); click(*path[len(path) // 2]); QTest.keyClick(w, Qt.Key.Key_Escape)
say("heavy"); shot("04_agir_hasar")
press(w.clear_button)

press(w.damage_buttons[LIGHT]); g = T.geo_to_screen(*b)
for i in range(12):
    click(*T.screen_to_geo(g[0] + 80 * math.cos(i * math.pi / 6), g[1] + 80 * math.sin(i * math.pi / 6)))
QTest.keyClick(w, Qt.Key.Key_Escape); say("light"); print("walk m", round(w.route.walk_m)); shot("05_az_hasar")
press(w.clear_button)

random.seed(3); press(w.random_button); say("random"); shot("06_rastgele_deprem")
press(w.page_group.button(1)); shot("07_analiz_dijkstra_astar"); press(w.page_group.button(0))
press(w.clear_button)

press(w.kind_group.button(1))
press(w.site_button); r = random.Random(28)
for p in [T.screen_to_geo(r.uniform(.15, .85) * T.width, r.uniform(.1, .9) * T.height) for _ in range(6)]: click(*p)
QTest.keyClick(w, Qt.Key.Key_Escape); print("sites", len(w.sites)); press(w.compute_button); say("held-karp"); shot("08_cok_hedef_heldkarp")
press(w.ordering_group.button(0)); say("greedy"); shot("09_cok_hedef_greedy")
press(w.ordering_group.button(1))
press(w.page_group.button(1)); shot("10_analiz_greedy_heldkarp")
os._exit(0)
