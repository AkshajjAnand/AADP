import webbrowser
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QDoubleSpinBox, QComboBox,
    QPushButton, QLabel, QLineEdit, QListWidget, QStackedWidget, QFrame, QScrollArea, QSizePolicy,QCheckBox,
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QIntValidator


class InstancePanel(QWidget):
    """The controls for ONE simulation instance (one aircraft)."""
    applied = Signal()

    def __init__(self, state, load_existing=False):
        super().__init__()
        self.state = state
        self.use_typed_iterations = False             # True while "Other" is selected

        sim_layout = QVBoxLayout(self)
        sim_layout.setContentsMargins(0, 0, 0, 0)

        grid = QGridLayout()
        grid.setVerticalSpacing(16)

        self.airspeed_box = QDoubleSpinBox()
        self.airspeed_box.setRange(0.0, float(state.max_airspeed))
        self.airspeed_box.setSuffix(" kts")
        self.airspeed_box.setDecimals(0)

        self.altitude_box = QDoubleSpinBox()
        self.altitude_box.setRange(0.0, state.max_altitude / 0.3048)  # meters -> feet
        self.altitude_box.setSuffix(" ft")
        self.altitude_box.setSingleStep(1000)
        self.altitude_box.setDecimals(0)

        self.aoa_box = QDoubleSpinBox()
        self.aoa_box.setRange(-20.0, 20.0)
        self.aoa_box.setSuffix(" °")
        self.aoa_box.setDecimals(0)

        self.sideslip_box = QDoubleSpinBox()
        self.sideslip_box.setRange(-20.0, 20.0)
        self.sideslip_box.setSuffix(" °")

        self.temp_mode_box = QComboBox()
        self.temp_mode_box.addItems(["static", "dynamic"])
        self.temp_mode_box.currentTextChanged.connect(self.on_temp_mode_changed)

        self.static_temp_box = QDoubleSpinBox()
        self.static_temp_box.setRange(180.0, 330.0)
        self.static_temp_box.setValue(288.15)
        self.static_temp_box.setSuffix(" K")

        self.solver_box = QComboBox()
        self.solver_box.addItem("Fast (Euler)", "EULER")
        self.solver_box.addItem("Accurate (RANS)", "RANS")

        # Turbulence Model Dropdown
        self.turbulence_box = QComboBox()
        self.turbulence_box.addItem("Spalart-Allmaras (SA)", "SA")
        self.turbulence_box.addItem("Shear Stress Transport (SST)", "SST")

        self.turbulence_field = self.field("Turbulence Model", self.turbulence_box)
        self.turbulence_field.hide()

        self.solver_box.currentIndexChanged.connect(
            lambda: self.turbulence_field.show() if self.solver_box.currentData() == "RANS" else self.turbulence_field.hide()
        )

        self.quality_box = QComboBox()
        self.quality_box.addItem("Quick preview", 20)
        self.quality_box.addItem("Standard", 1000)
        self.quality_box.addItem("High accuracy", 5000)
        self.quality_box.addItem("Other", -1)                                     # -1 = marker, never a real count
        self.quality_box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)         # typed text must not become a new list item
        self.quality_box.setValidator(QIntValidator(1, 20000, self.quality_box))  # digits only, 1 to 20000
        self.quality_box.currentIndexChanged.connect(self.on_quality_changed)

        self.visual_box = QComboBox()
        self.visual_box.addItem("Surface File", "surface")
        self.visual_box.addItem("Volume File", "volume")

        self.keep_bg_normal_box = QCheckBox("Keep Bg Normal")
        self.keep_bg_normal_box.setChecked(bool(getattr(state, "keep_bg_normal", True)))

        # Add fields to grid
        self.sideslip_field = self.field("Sideslip", self.sideslip_box)
        grid.addWidget(self.field("Airspeed", self.airspeed_box), 0, 0)
        grid.addWidget(self.field("Altitude", self.altitude_box), 0, 1)
        grid.addWidget(self.field("Angle of Attack (AoA)", self.aoa_box), 1, 0)
        grid.addWidget(self.sideslip_field, 1, 1)
        self.sideslip_field.hide()

        grid.addWidget(self.field("Temperature mode", self.temp_mode_box), 2, 0)
        grid.addWidget(self.field("Air temperature", self.static_temp_box), 2, 1)
        grid.addWidget(self.field("Solver", self.solver_box), 3, 0)
        grid.addWidget(self.turbulence_field, 3, 1)                       # right of Solver
        grid.addWidget(self.field("Quality", self.quality_box), 4, 0)     # under Solver
        grid.addWidget(self.field("Visual", self.visual_box), 4, 1)
        grid.addWidget(self.keep_bg_normal_box, 5, 0)

        self.error_label = QLabel("")
        self.error_label.setObjectName("error") 
        self.apply_button = QPushButton("Apply")
        self.apply_button.setObjectName("primary")
        self.apply_button.setFixedHeight(44) 
        self.apply_button.clicked.connect(self.apply_values)

        sim_layout.addLayout(grid)
        sim_layout.addStretch()
        sim_layout.addWidget(self.error_label)
        sim_layout.addWidget(self.apply_button)

        if load_existing:
            self.airspeed_box.setValue(float(state.airspeed or 0.0))
            self.altitude_box.setValue(float(state.altitude or 0.0) / 0.3048)
            self.aoa_box.setValue(float(state.aoa or 0.0))
            self.sideslip_box.setValue(float(state.sideslip or 0.0))
            if state.sideslip:
                self.sideslip_field.show()

            self.temp_mode_box.setCurrentText(state.temperature_mode)
            self.static_temp_box.setEnabled(state.temperature_mode == "static")
            self.static_temp_box.setValue(float(state.static_temperature or 288.15))

            for box, val in (
                (self.solver_box, state.solver_mode),
                (self.turbulence_box, state.turb_model),
                (self.quality_box, state.iterations),
                (self.visual_box, state.visual_mode),
            ):
                if (idx := box.findData(val)) >= 0:
                    box.setCurrentIndex(idx)

            if state.iterations and self.quality_box.findData(state.iterations) < 0:
                self.quality_box.setCurrentIndex(self.quality_box.findData(-1))   # fires on_quality_changed
                self.quality_box.setEditText(str(int(state.iterations)))

            self.turbulence_field.setVisible(state.solver_mode == "RANS")
            self.keep_bg_normal_box.setChecked(bool(getattr(state, "keep_bg_normal", True)))

    def field(self, label_text, widget):
        container = QWidget()
        column = QVBoxLayout(container)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(QLabel(label_text))
        column.addWidget(widget)
        return container

    def on_temp_mode_changed(self, mode):
        self.static_temp_box.setEnabled(mode == "static")

    def on_quality_changed(self, index):
        if self.quality_box.currentData() == -1:         # "Other": let the user type
            self.use_typed_iterations = True
            self.quality_box.setEditable(True)
            line = self.quality_box.lineEdit()
            if line is not None:
                line.clear()
                line.setPlaceholderText("Number Of Iterations")
                line.setFocus()
        else:                                             # a preset: back to a normal dropdown
            self.use_typed_iterations = False
            self.quality_box.setEditable(False)

    def apply_values(self):
        try:
            self.state.altitude = self.altitude_box.value() * 0.3048
            self.state.temperature_mode = self.temp_mode_box.currentText()
            self.state.static_temperature = self.static_temp_box.value()
            self.state.aoa = self.aoa_box.value()
            self.state.sideslip = self.sideslip_box.value()
            self.state.solver_mode = self.solver_box.currentData()
            if self.use_typed_iterations:
                text = self.quality_box.currentText().strip()
                if not text.isdigit() or int(text) < 1:
                    raise ValueError("Type a number of iterations (1 or more).")
                self.state.iterations = int(text)
            else:
                self.state.iterations = self.quality_box.currentData()
            self.state.turb_model = self.turbulence_box.currentData() if self.state.solver_mode == "RANS" else None
            self.state.visual_mode = self.visual_box.currentData()
            self.state.keep_bg_normal = self.keep_bg_normal_box.isChecked()
            self.state.set_airspeed(self.airspeed_box.value())
            self.state.set_airspeed(self.airspeed_box.value())
        except ValueError as error:
            self.error_label.setText(str(error))
            return
        self.error_label.setText("")
        self.applied.emit()


class SimulationWindow(QWidget):
    new_instance_requested = Signal()

    def __init__(self, state, converted_mesh_path=None, load_existing=False, shared=False):
        super().__init__()
        self.setObjectName("page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.state = state
        self.can_close = False

        self.setWindowTitle("AADP Settings")
        self.resize(600, 580)             # starting size
        self.setMinimumSize(600, 580) 
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.CustomizeWindowHint
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
        )

        # --- Sidebar Menu & Stacked Pages ---#
        self.sidebar = QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(170)

        self.stack = QStackedWidget()

        # --- Tab 1: Simulation Settings ---#
        self.entries = []                                   # one (state, heading, panel) per instance
        if converted_mesh_path is not None or shared:
            self.instances_layout = QVBoxLayout()           # headings and panels, top to bottom
            self.instances_layout.setSpacing(30)

            container = QWidget()
            container_layout = QVBoxLayout(container)
            container_layout.addLayout(self.instances_layout)

            if shared:
                plus_row = QHBoxLayout()
                self.add_instance_button = QPushButton("+")
                self.add_instance_button.setFixedSize(40, 40)
                self.add_instance_button.setToolTip("Open another simulation (max 5)")
                self.add_instance_button.clicked.connect(lambda: self.new_instance_requested.emit())
                plus_row.addWidget(self.add_instance_button)
                plus_row.addStretch()
                container_layout.addLayout(plus_row)        # sits below the last instance
            container_layout.addStretch()

            self.instances_scroll = QScrollArea()
            self.instances_scroll.setWidgetResizable(True)
            self.instances_scroll.setFrameShape(QFrame.Shape.NoFrame)
            self.instances_scroll.setWidget(container)

            if not shared:                                  # first-time setup window: just one panel
                self.add_instance(state, load_existing)

            self.sidebar.addItem("Simulation Settings")
            self.stack.addWidget(self.instances_scroll)

        # --- Tab 2: AeroMind Settings Widget ---#
        aeromind_widget = QWidget()
        aeromind_layout = QVBoxLayout(aeromind_widget)
        aeromind_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        aeromind_layout.setSpacing(16)

        self.ai_provider_box = QComboBox()
        self.ai_provider_box.addItem("Gemini", "Gemini")
        self.ai_provider_box.addItem("OpenAI", "OpenAI")
        self.ai_provider_box.addItem("Anthropic", "Anthropic")

        index = self.ai_provider_box.findText(state.ai_provider)
        if index >= 0:
            self.ai_provider_box.setCurrentIndex(index)

        self.api_key_box = QLineEdit()
        self.api_key_box.setFixedWidth(180)
        self.api_key_box.setPlaceholderText("Enter API Key...")
        if state.api_key:
            self.api_key_box.setText(state.api_key)

        row_layout = QHBoxLayout()
        row_layout.addWidget(self.field("AI Model Provider", self.ai_provider_box))
        row_layout.addWidget(self.field("API Key", self.api_key_box))

        aeromind_layout.addLayout(row_layout)
        aeromind_layout.addStretch()

        self.sidebar.addItem("AeroMind Settings")
        self.stack.addWidget(aeromind_widget)

        # --- Tab 3: Performance Suite (only when a simulation exists) ---#
        if shared:
            performance_widget = QWidget()
            performance_layout = QVBoxLayout(performance_widget)
            performance_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
            performance_layout.setSpacing(16)

            performance_title = QLabel("Performance Suite")
            performance_title.setStyleSheet("font-size: 30px; font-weight: 600;")
            performance_hint = QLabel("Run a simulation to compare results here.")
            performance_hint.setWordWrap(True)

            performance_layout.addWidget(performance_title)
            performance_layout.addWidget(performance_hint)
            performance_layout.addStretch()

            self.sidebar.addItem("Performance Suite")
            self.stack.addWidget(performance_widget)

        # --- Tab 4: Rate Us Widget ---#
        rate_widget = QWidget()
        rate_layout = QVBoxLayout(rate_widget)

        rate_label = QLabel(
            "If you enjoy using AADP, consider leaving a GitHub Star ⭐\n"
            "or sharing feedback in the Discussions tab."
        )
        rate_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        rate_label.setWordWrap(True)
        rate_label.setStyleSheet("""
            QLabel {
                font-family: SF Pro Display, "SF Pro Display", "Segoe UI", Roboto, sans-serif;
                font-size: 16px;
                color: #333333;
            }
        """)

        rate_button = QPushButton("Rate Us !")
        rate_button.setObjectName("primary")   # black,like New Simulation Button
        rate_button.setFixedSize(160, 44)      
        rate_button.clicked.connect(self.open_repo)

        rate_layout.addStretch()
        rate_layout.addWidget(rate_label, alignment=Qt.AlignmentFlag.AlignHCenter)
        rate_layout.addSpacing(12)
        rate_layout.addWidget(rate_button, alignment=Qt.AlignmentFlag.AlignHCenter)
        rate_layout.addStretch()

        self.sidebar.addItem("Rate Us")
        self.stack.addWidget(rate_widget)

        # Connect sidebar after all available tabs are added
        self.sidebar.currentRowChanged.connect(self.switch_page)
        self.sidebar.setCurrentRow(0)

        # Main Window Layout
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(12)
        main_layout.addWidget(self.sidebar)

        divider = QFrame()                               # <- add these 3 lines
        divider.setObjectName("divider")
        divider.setFixedWidth(1)

        main_layout.addWidget(divider)   
        main_layout.addWidget(self.stack)

    def switch_page(self, index):
        self.stack.setCurrentIndex(index)

    def open_repo(self):
        webbrowser.open("https://github.com/AkshajjAnand/AADP")

    def field(self, label_text, widget):
        container = QWidget()
        column = QVBoxLayout(container)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(QLabel(label_text))
        column.addWidget(widget)
        return container

    def add_instance(self, state, load_existing=True):
        index = len(self.entries)

        heading = QLabel(f"Instance {index + 1}")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet("font-size: 30px; font-weight: 600;")
        panel = InstancePanel(state, load_existing)
        panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)   # keep full height, scroll instead of squashing

        self.instances_layout.addWidget(heading)
        self.instances_layout.addWidget(panel)
        heading.setVisible(index > 0)                      # no heading above the first instance
        self.entries.append((state, heading, panel))
        return panel

    def remove_instance(self, state):
        for entry in self.entries:
            if entry[0] is state:
                _, heading, panel = entry
                self.entries.remove(entry)
                self.instances_layout.removeWidget(heading)
                self.instances_layout.removeWidget(panel)
                heading.deleteLater()
                panel.deleteLater()
                break
        for i, (_, heading, _) in enumerate(self.entries):  # renumber what's left
            heading.setText(f"Instance {i + 1}")
            heading.setVisible(i > 0)

    def show_instance(self, state):
        for s, heading, _ in self.entries:
            if s is state:
                bar = self.instances_scroll.verticalScrollBar()
                QTimer.singleShot(0, lambda: bar.setValue(heading.y()))   # after the layout has run
                return

    def closeEvent(self, event):
        self.resize(600, 580)
        super().closeEvent(event)


def open_AADP_Settings(state, converted_mesh_path=None, load_existing=False, shared=False):
    window = SimulationWindow(
        state,
        converted_mesh_path=converted_mesh_path,
        load_existing=load_existing,
        shared=shared,
    )
    window.show()
    return window