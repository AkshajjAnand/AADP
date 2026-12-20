# SLICE.PY
# Click-to-slice for the viewer. The user clicks the aircraft, a small popup offers three cut
# directions, and the viewer switches to a 2D slice with a slider and a Back button.
# This file only handles the clicking and the controls. Vtu_Visualiser does the drawing.

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QSlider, QVBoxLayout

SLIDER_STEPS = 1000

POPUP_STYLE = """
QFrame#SlicePopup { background-color: #F2F0EC; border: 1px solid #111111; border-radius: 10px; }
QFrame#SlicePopup QLabel { border: none; background: transparent; color: #111111; font-weight: 600; }
QFrame#SlicePopup QPushButton { font-size: 12px; padding: 4px 10px; border-radius: 8px; }
"""

# (button text, axis the plane is perpendicular to)
CUTS = (
    ("Wing section (Y)", "y"),
    ("Cross-section (X)", "x"),
    ("Plan view (Z)", "z"),
)


class SliceTool:
    def __init__(self, viz):
        self.viz = viz
        self.plotter = viz.plotter
        self.picked_point = None
        self.axis = "y"
        self.lo = 0.0                      # slider range along the cut axis, from the aircraft's bounds
        self.hi = 1.0

        # Permanent hint, so people know the click does something
        self.hint = QLabel("Click the aircraft to slice", self.plotter)
        self.hint.setStyleSheet("color: #111111; background: transparent; font-size: 13px;")
        self.hint.move(60, 20)
        self.hint.adjustSize()

        # Popup that appears next to the click
        self.popup = QFrame(self.plotter)
        self.popup.setObjectName("SlicePopup")
        self.popup.setStyleSheet(POPUP_STYLE)
        popup_layout = QVBoxLayout(self.popup)
        popup_layout.setContentsMargins(10, 8, 10, 10)
        popup_layout.setSpacing(6)
        popup_layout.addWidget(QLabel("Slice here"))
        for text, axis in CUTS:
            button = QPushButton(text)
            button.clicked.connect(lambda checked=False, a=axis: self.start_slice(a))
            popup_layout.addWidget(button)
        self.popup.hide()

        # Slice view controls: back button, slider, readout
        self.back_button = QPushButton("← Back to 3D", self.plotter)
        self.back_button.setFixedSize(130, 40)
        self.back_button.move(60, 10)
        self.back_button.clicked.connect(lambda checked=False: self.viz.exit_slice())

        self.slider = QSlider(Qt.Orientation.Horizontal, self.plotter)
        self.slider.setRange(0, SLIDER_STEPS)
        self.slider.setFixedWidth(220)
        self.slider.move(205, 19)
        self.slider.setTracking(False)     # redraw only when released, a cut through millions of cells isn't instant
        self.slider.sliderMoved.connect(lambda raw: self.update_label(self.slider_to_value(raw)))
        self.slider.valueChanged.connect(lambda raw: self.viz.set_slice_value(self.slider_to_value(raw)))

        self.label = QLabel("", self.plotter)
        self.label.setStyleSheet("color: #111111; background: transparent; font-size: 13px;")
        self.label.move(435, 21)

        # Hide the popup as soon as the camera starts moving, or it would drift away from its marker
        self.plotter.iren.add_observer("InteractionEvent", lambda *args: self.popup.hide())

        self.show_3d_controls()

    # ---- picking (3D view only) ----
    def enable_picking(self):
        self.plotter.disable_picking()     # never stack two pickers
        self.plotter.enable_surface_point_picking(
            callback=self.on_pick,
            show_message=False,
            show_point=True,
            left_clicking=True,
            color="red",
            point_size=12,
        )

    def disable_picking(self):
        self.plotter.disable_picking()

    def on_pick(self, point):
        if point is None:
            return
        self.picked_point = [float(c) for c in point]
        pos = self.plotter.mapFromGlobal(QCursor.pos())      # where the mouse is, in viewer pixels
        self.popup.adjustSize()
        x = max(0, min(pos.x() + 12, self.plotter.width() - self.popup.width()))
        y = max(0, min(pos.y() + 12, self.plotter.height() - self.popup.height()))
        self.popup.move(x, y)
        self.popup.show()
        self.popup.raise_()

    # In SliceTool.start_slice(self, axis)
    def start_slice(self, axis):
        if self.picked_point is None:
            return
        value = self.picked_point["xyz".index(axis)]
        self.popup.hide()
        self.viz.enter_slice(axis, value, focus_point=self.picked_point)

    # ---- which controls are visible ----
    def show_3d_controls(self):
        self.back_button.hide()
        self.slider.hide()
        self.label.hide()
        self.popup.hide()
        self.hint.show()

    def show_slice_controls(self, axis, value, bounds):
        self.axis = axis
        idx = "xyz".index(axis)
        self.lo, self.hi = bounds[2 * idx], bounds[2 * idx + 1]

        span = (self.hi - self.lo) or 1.0
        self.slider.blockSignals(True)     # setting the start position must not trigger a redraw
        self.slider.setValue(round((value - self.lo) / span * SLIDER_STEPS))
        self.slider.blockSignals(False)
        self.update_label(value)

        self.hint.hide()
        self.popup.hide()
        self.back_button.show()
        self.slider.show()
        self.label.show()

    def slider_to_value(self, raw):
        return self.lo + raw / SLIDER_STEPS * (self.hi - self.lo)

    def update_label(self, value):
        self.label.setText(f"{self.axis} = {value:.2f} m")
        self.label.adjustSize()