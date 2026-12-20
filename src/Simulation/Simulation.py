from PySide6.QtWidgets import QMainWindow, QSplitter, QWidget, QVBoxLayout, QLabel, QProgressBar, QPushButton
from PySide6.QtCore import Qt, QProcess, Signal
from PySide6.QtGui import QIcon
from Simulation.Visualiser import Vtu_Visualiser
from pathlib import Path
import re

from Simulation.Settings import open_AADP_Settings
from Cfg_Gen import write_cfg

PHYSICS_FIELDS = (
    "airspeed",
    "altitude",
    "aoa",
    "sideslip",
    "temperature_mode",
    "static_temperature",
    "solver_mode",
    "turb_model",
    "iterations",
)


def _physics_snapshot(state):
    return tuple(getattr(state, attr, None) for attr in PHYSICS_FIELDS)


PROJECT_FOLDER = Path(__file__).resolve().parents[2]    # Simulation.py -> Simulation -> SourceCode -> project
SU2_PATH = PROJECT_FOLDER / "CFD" / "bin" / "SU2_CFD"
VISUAL_FOLDER = PROJECT_FOLDER / "Assets" / "Visual"
ICON_PATH = str(PROJECT_FOLDER / "Assets" / "Cog.svg")


class AADPMainWindow(QMainWindow):

    settings_requested = Signal()
    closed = Signal()

    def __init__(self, state, cfg_path):
        self.settings_window = None
        super().__init__()
        self.state = state
        self.cfg_path = cfg_path
        self.setWindowTitle("AADP")
        self.resize(1400, 800)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        central = QWidget()
        central.setObjectName("CentralSimWidget")
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        main_layout.addWidget(self.splitter, stretch=1)

        self.visualiser = Vtu_Visualiser(self)
        self.results_panel = QWidget()             # AI / performance side
        self.results_panel.setObjectName("page")
        layout = QVBoxLayout(self.results_panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(QLabel("AeroMind results go here"))
        layout.addStretch()

        self.splitter.addWidget(self.visualiser.plotter)
        self.settings_button = QPushButton(self.visualiser.plotter)
        self.settings_button.setIcon(QIcon(ICON_PATH))
        self.settings_button.setFixedSize(40, 40)
        self.settings_button.move(10, 10)
        self.settings_button.clicked.connect(self.open_settings)
        self.settings_button.raise_()
        self.splitter.addWidget(self.results_panel)


        self.splitter.setChildrenCollapsible(False)
        self.splitter.setStretchFactor(0, 4)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([1120, 280])
        self.splitter.setHandleWidth(2)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False) 
        self.progress.setRange(0, 0)           # 0,0 = "busy" animation, no percentage yet
        status = self.statusBar()
        status.setContentsMargins(0, 0, 0, 0)
        status.setSizeGripEnabled(False)
        status.addWidget(self.progress, 1)

        self._last_physics = _physics_snapshot(state)
        self.run_su2(cfg_path)                     # start SU2 as soon as the window is built

    def open_settings(self):
        self.settings_requested.emit()

    def apply_settings(self, state=None):
        target_state = state if state is not None else self.state
        self.state = target_state

        current_physics = _physics_snapshot(target_state)
        target_vtu = VISUAL_FOLDER / f"{target_state.aircraft_name}_{target_state.visual_mode}.vtu"

        if current_physics != self._last_physics or not target_vtu.exists():
            self._last_physics = current_physics
            self.rerun_simulation()
            return

        if self.visualiser.view_path != target_vtu:
            self.visualiser.chosen_vtu_check(target_state, VISUAL_FOLDER)
        else:
            self.visualiser.sync_state(target_state, redraw=True)

    def rerun_simulation(self):
        self.cfg_path = write_cfg(self.state, self.state.mesh_path)
        self.progress.setRange(0, 0)
        self.progress.show()
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.terminate()
            if not self.process.waitForFinished(2000):
                self.process.kill()
                self.process.waitForFinished(2000)
        self.run_su2(self.cfg_path)

    def run_su2(self, cfg_path):
        VISUAL_FOLDER.mkdir(parents=True, exist_ok=True)

        self.process = QProcess(self)
        self.process.setWorkingDirectory(str(VISUAL_FOLDER))

        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.errorOccurred.connect(lambda err: print("SU2 failed to start:", err, SU2_PATH))

        self.process.readyReadStandardOutput.connect(self.on_su2_output_percentage)
        self.process.finished.connect(self.on_su2_finished)
        self.process.start("mpirun", ["-np", "2", str(SU2_PATH), str(Path(cfg_path).resolve())])

    def on_su2_output_percentage(self):
        while self.process.canReadLine():
            line = bytes(self.process.readLine().data()).decode(errors="replace")
            print(line, end="")

            match = re.match(r"^\|\s*(\d+)\s*\|", line)    # table row: "|   12 |  ..."
            if match is None:
                continue

            iteration = int(match.group(1))
            if self.progress.maximum() == 0:               # still in busy mode: first real row
                self.progress.setRange(0, self.state.iterations)
            self.progress.setValue(min(iteration, self.state.iterations))

    def on_su2_finished(self, exit_code, exit_status):
        if exit_code != 0:
            print(f"SU2 failed with exit code {exit_code}")
            self.progress.hide()
            return

        self._last_physics = _physics_snapshot(self.state)
        self.progress.setRange(0, 1)
        self.progress.setValue(1)
        self.progress.hide()
        self.visualiser.chosen_vtu_check(self.state, VISUAL_FOLDER)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = self.splitter.width()
        left = int(w * 0.8)
        self.splitter.setSizes([left, max(0, w - left)])

    def closeEvent(self, event):
        if self.process.state() != QProcess.ProcessState.NotRunning:
            self.process.kill()
        if self.settings_window is not None:
            self.settings_window.close()
        self.visualiser.close()
        self.closed.emit()
        super().closeEvent(event)