# AADP.PY
# UI INTERFACE FOR ENTERING AIRCRAFT VALUES WHICH THEN GO TO PHYSICS ENGINE.

#Path imports
from functools import partial
from pathlib import Path
import sys

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QFileDialog,
    QStackedWidget,
    QLabel,
    QMessageBox,
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QFont
import json

# Inter python imports
from Info_Dump.State import AircraftState
from Meshing_Pipeline.Loader_3D import load_3D_Model
from Meshing_Pipeline.Model_Converter import convert_mesh
from Cfg_Gen import write_cfg, missing_fields
from Theme import APP_STYLE

from Simulation.Settings import open_AADP_Settings, SimulationWindow
from Simulation.Simulation import AADPMainWindow

if getattr(sys, "frozen", False):
    # Running as PyInstaller app
    PROJECT_FOLDER = Path(sys.executable).parent.parent / "Resources"
else:
    # Running normally from SourceCode/AADP.py
    PROJECT_FOLDER = Path(__file__).parent.parent

PRESETS_FOLDER = PROJECT_FOLDER / "Assets" / "Presets"
icon_path = str(PROJECT_FOLDER / "Assets" / "Cog.svg")
Logo_Icon_path = str(PROJECT_FOLDER / "Assets" / "AADP-Logo.icns")


def new_sim():

    presets = load_presets()

    if len(presets) > 0:
        refresh_presets()
        stack.setCurrentWidget(preset_page)
        return

    file, _ = QFileDialog.getOpenFileName(
        window,
        "Select Aircraft Preset",
        str(PROJECT_FOLDER),
        "JSON Files (*.json)"
    )

    if file:
        print("Selected:", file)
        load_aircraft(file)

def load_aircraft(location):

    source = Path(location)
    destination = PRESETS_FOLDER / source.name

    # Only copy if it is not already in Presets
    if source.resolve() != destination.resolve():

        destination.write_text(source.read_text())
    refresh_presets()


def load_presets(): #This Checks the Presets folder for .json presets
    presets = []

    if PRESETS_FOLDER.exists():

      for file in PRESETS_FOLDER.iterdir():

        if file.suffix.lower() == ".json":
          presets.append(file)
    return presets


#THE ADD BUTTON FUNCTION
def add_preset():

    file, _ = QFileDialog.getOpenFileName(
        window,
        "Select Aircraft Preset",
        str(PROJECT_FOLDER),
        "JSON Files (*.json)"
    )

    if file:
        load_aircraft(file)

# Clearing Presets

def clear_presets():
    while preset_layout.count():
        item = preset_layout.takeAt(0)

        if item is None:
            break

        widget = item.widget()

        if widget is not None:
            widget.deleteLater()

# Adding Delete Function to the Presets

def delete_preset(preset_path):

    if preset_path.exists():
        preset_path.unlink()   # Deletes JSON file

    refresh_presets()

class PresetCard(QWidget):

    def __init__(self, preset):
        super().__init__()

        self.preset = preset

        self.setFixedSize(130, 130)

        # Main preset buttons
        self.button = QPushButton(preset.stem, self)
        self.button.setGeometry(0, 0, 130, 130)

        self.button.clicked.connect(self.open_preset)

        # Trash button overlay
        self.delete_button = QPushButton("🗑️", self)
        self.delete_button.setGeometry(130 - 35, 5, 30, 30)

        self.delete_button.setStyleSheet("""
            QPushButton {
                background: transparent;
                border: none;
                font-size: 18px;
            }""")

        self.delete_button.clicked.connect(self.delete)


    def delete(self):

        if self.preset.exists():
            self.preset.unlink()

        refresh_presets()

    def open_preset(self):
        chosen_file_path = str(self.preset)
        print(f"User clicked on preset. File location: {chosen_file_path}")

        with open(chosen_file_path, "r") as f:
            file_content = json.load(f)
            print("Successfully opened file! Data contents:", file_content)

        state = AircraftState()
        state.load_json(chosen_file_path)
        state.aircraft_name = unique_name(state.aircraft_name)

        mesh_path = load_3D_Model()      # copied .su2 path, or None if the user cancelled
        if mesh_path is None:
            return

        # Test values
        state.altitude = 0.0
        state.static_temperature = 288.15
        state.set_airspeed(250)

        if state.model_type == "wing":
            converted_mesh_path = mesh_path      # wings skip the converter; the user's mesh is used as-is
            state.mesh_path = converted_mesh_path
        else:
            try:
                converted_mesh_path = convert_mesh(mesh_path, state, PROJECT_FOLDER / "Assets" / "Converted_Mesh")
                state.mesh_path = converted_mesh_path
            except ValueError as error:
                print("Mesh conversion failed:", error)
                return

        self.state = state # Points Back To AircraftState() Object this self is on the Card.
        self.converted_mesh_path = converted_mesh_path # tied to this card, so it lives as long as the card does
        self.sim_window = open_AADP_Settings(state, converted_mesh_path)
        self.cfg_timer = QTimer(self)             # tied to this card, so it lives as long as the card does
        self.cfg_timer.timeout.connect(self.try_write_cfg)
        self.cfg_timer.start(500)                 # re-checks every half second

    def try_write_cfg(self):
        if missing_fields(self.state):
            return                                # still waiting, the timer calls this again
        self.cfg_timer.stop()
        try:
            cfg_path = write_cfg(self.state, self.converted_mesh_path)
        except ValueError as error:
            QMessageBox.warning(None, "AADP", str(error))
            return
        print("Config written.")

        self.main_window = AADPMainWindow(self.state, cfg_path)
        track_sim(self.main_window)
        self.main_window.show()
        window.hide()
        self.sim_window.close()


#Refreshing the Presets
def refresh_presets():

    clear_presets()

    presets = load_presets()

    for preset in presets:
        card = PresetCard(preset)

        preset_layout.addWidget(card)

    # Add button always exists
    plus_button = QPushButton("+")
    plus_button.setFixedSize(130, 130)
    plus_button.clicked.connect(add_preset)
    preset_layout.addWidget(plus_button)


sim_window = None

def open_settings():
    global sim_window
    state = AircraftState()
    sim_window = open_AADP_Settings(state, converted_mesh_path=None)

MAX_SIMS = 5
open_sims = []         # every running simulation window; this list also keeps them alive

def unique_name(base):
    # Same aircraft twice -> "A350-1000", then "A350-1000_2", and so on, so output files never collide
    taken = {sim.state.aircraft_name for sim in open_sims}
    if base not in taken:
        return base
    n = 2
    while f"{base}_{n}" in taken:
        n += 1
    return f"{base}_{n}"

shared_settings = None      # the one common settings window for every instance

def get_shared_settings():
    global shared_settings
    if shared_settings is None:
        shared_settings = SimulationWindow(AircraftState(), shared=True)
        shared_settings.new_instance_requested.connect(request_new_instance)
    return shared_settings

def show_shared_settings(sim):
    settings = get_shared_settings()
    settings.show()
    settings.raise_()
    settings.activateWindow()
    settings.show_instance(sim.state)

def track_sim(sim):
    open_sims.append(sim)
    settings = get_shared_settings()
    panel = settings.add_instance(sim.state)
    panel.applied.connect(lambda s=sim.state, win=sim: win.apply_settings(s))
    sim.settings_requested.connect(partial(show_shared_settings, sim))

    def on_closed():
        if sim in open_sims:
            open_sims.remove(sim)
        settings.remove_instance(sim.state)
    sim.closed.connect(on_closed)

def request_new_instance():
    if len(open_sims) >= MAX_SIMS:
        QMessageBox.information(None, "AADP", f"You can have at most {MAX_SIMS} simulations open at once. Close one first.")
        return
    get_shared_settings().hide()          # so the settings window doesn't cover the picker
    refresh_presets()
    stack.setCurrentWidget(preset_page)
    window.show()
    window.raise_()
    window.activateWindow()

if __name__ == "__main__":
    #UI
    app = QApplication(sys.argv)
    app.setStyleSheet(APP_STYLE)
    app.setWindowIcon(QIcon(Logo_Icon_path))

    window = QMainWindow()
    window.setWindowTitle("AADP")
    window.resize(1280, 720)

    # Create the central widget
    central = QWidget()
    central.setObjectName("central")
    window.setCentralWidget(central)

    main_layout = QVBoxLayout(central)

    stack = QStackedWidget()

    main_layout.addWidget(stack)

    # Making Home Page

    home_page = QWidget()
    home_layout = QVBoxLayout(home_page)

    home_layout.addStretch()

    wordmark = QLabel("AADP")
    wordmark.setObjectName("wordmark")
    wordmark.setAlignment(Qt.AlignmentFlag.AlignCenter)
    wordmark_font = QFont("Helvetica Neue")
    wordmark_font.setPixelSize(76)
    wordmark_font.setBold(True)
    wordmark_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 14)
    wordmark.setFont(wordmark_font)
    home_layout.addWidget(wordmark)

    tagline = QLabel("AI aircraft design and performance")
    tagline.setObjectName("tagline")
    tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
    tagline_font = QFont("Helvetica Neue")
    tagline_font.setPixelSize(13)
    tagline_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3)
    tagline.setFont(tagline_font)
    home_layout.addSpacing(14)
    home_layout.addWidget(tagline)

    home_layout.addSpacing(40)

    new_button = QPushButton("New Simulation")
    new_button.setObjectName("primary")
    new_button.setFixedSize(220, 52)
    new_button.clicked.connect(new_sim)
    home_layout.addWidget(new_button, alignment=Qt.AlignmentFlag.AlignCenter)

    home_layout.addSpacing(12)

    settings_button = QPushButton("Settings")
    settings_button.setFixedSize(220, 46)
    settings_button.clicked.connect(open_settings)
    home_layout.addWidget(settings_button, alignment=Qt.AlignmentFlag.AlignCenter)

    home_layout.addStretch()

    # Making The Presets Page

    preset_page = QWidget()
    preset_page_layout = QVBoxLayout(preset_page)
    preset_page_layout.setContentsMargins(10, 10, 10, 10)    # same edge gap as the cog in the viewer

    # Top bar: settings cog and back arrow on the left
    preset_top_bar = QHBoxLayout()
    preset_top_bar.setSpacing(8)                             # small gap between cog and arrow

    preset_settings_button = QPushButton()
    preset_settings_button.setIcon(QIcon(icon_path))
    preset_settings_button.setFixedSize(40, 40)
    preset_settings_button.clicked.connect(open_settings)
    preset_top_bar.addWidget(preset_settings_button)

    back_button = QPushButton("←")
    back_button.setFixedSize(40, 40)
    back_button.setStyleSheet("font-size: 20px;")
    back_button.clicked.connect(lambda: stack.setCurrentWidget(home_page))
    preset_top_bar.addWidget(back_button)

    preset_top_bar.addStretch()
    preset_page_layout.addLayout(preset_top_bar)

    # Cards: start at the top-left
    preset_layout = QHBoxLayout()
    preset_layout.setSpacing(12)
    preset_layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    preset_page_layout.addLayout(preset_layout)

    preset_page_layout.addStretch()

    stack.addWidget(home_page)

    stack.addWidget(preset_page)

    stack.setCurrentWidget(home_page)

    #Start/Quit AADP
    window.show()
    sys.exit(app.exec())