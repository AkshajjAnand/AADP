from pathlib import Path
from pyvistaqt import QtInteractor
import pyvista as pv
from PySide6.QtWidgets import QComboBox
import numpy as np
from Simulation.Slice import SliceTool

PROJECT_FOLDER = Path(__file__).resolve().parents[2]
VISUAL_FOLDER = PROJECT_FOLDER / "Assets" / "Visual"

# Colour bar layout, as fractions of the window (0 to 1). Measured from the bottom-left.
BAR_X = 0.03
BAR_Y = 0.08
BAR_LENGTH = 0.30
BAR_THICKNESS = 0.06

# Units shown in brackets. Keys are the real SU2 array names. Dimensionless ones are left out.
UNITS = {
    "Density": "kg/m³",
    "Momentum": "kg/(m²·s)",
    "Energy": "J/m³",
    "Pressure": "Pa",
    "Temperature": "K",
    "Velocity": "m/s",
    "Heat_Flux": "W/m²",
    "Laminar_Viscosity": "Pa·s",
    "Eddy_Viscosity": "Pa·s",
    "Nu_Tilde": "m²/s",
    "Turb_Kin_Energy": "m²/s²",
    "Omega": "1/s",
}


class Vtu_Visualiser:
    def __init__(self, parent=None):
        self.plotter = QtInteractor(parent)
        self.plotter.enable_terrain_style(mouse_wheel_zooms=True, shift_pans=True)  # type: ignore
        self.mesh: pv.DataSet | None = None                        # what's drawn (and what the dropdown lists)
        self.current_scalars: str | None = "Pressure_Coefficient"  # what's currently coloured

        # Where the files live, so slice mode can fetch the other one from disk
        self.visual_folder: Path | None = None
        self.aircraft_name = ""
        self.view_path: Path | None = None                         # the file shown in normal 3D view
        self.saved_camera = None                                   # restored when leaving slice mode

        # Background & slice state
        self.keep_bg_normal = True
        self.slice_axis: str | None = None                         # None = normal 3D view
        self.slice_value = 0.0
        self.surface_mesh: pv.DataSet | None = None                # aircraft skin, for the black outline
        self.last_slice_bounds = None

        self.array_box = QComboBox(self.plotter)       # parent = plotter, so it floats over the 3D view
        self.array_box.setFixedWidth(250)
        self.array_box.currentIndexChanged.connect(self.on_array_changed)
        self.array_box.raise_()
        self.array_box.hide()                          # shown once a result file is loaded

        self.slice_tool = SliceTool(self)

    def chosen_vtu_check(self, state, visual_folder=VISUAL_FOLDER):
        self.sync_state(state, redraw=False)
        vtu_to_load = visual_folder / f"{state.aircraft_name}_{state.visual_mode}.vtu"
        if not vtu_to_load.exists():
            print("Expected file not found:", vtu_to_load)
            print("Files in Visual:", [p.name for p in visual_folder.iterdir()])
            return
        self.visual_folder = visual_folder
        self.aircraft_name = state.aircraft_name
        self.view_path = vtu_to_load
        self.load_vtu(vtu_to_load)

    def load_vtu(self, path):
        self.slice_axis = None                         # a freshly loaded file always starts in normal 3D
        mesh = pv.read(path)
        if not isinstance(mesh, pv.DataSet):           # pv.read can also return a MultiBlock, which has no point_data
            print("Unexpected file contents:", type(mesh))
            return
        self.mesh = mesh
        print(self.mesh.array_names)
        self.add_velocity()
        self.populate_dropdown()
        self.draw(reset_camera=True)                   # new file -> frame the aircraft
        self.plotter.view_yz()  # type: ignore
        self.slice_tool.show_3d_controls()

    def add_velocity(self):
        if self.mesh is None:
            return
        # SU2 writes Momentum (= density * velocity), not velocity itself, so derive it
        data = self.mesh.point_data
        if "Momentum" in data and "Density" in data:
            data["Velocity"] = data["Momentum"] / data["Density"][:, None]

    def populate_dropdown(self):
        if self.mesh is None:
            return
        names = list(self.mesh.point_data.keys())

        self.array_box.blockSignals(True)              # otherwise refilling the box fires on_array_changed
        self.array_box.clear()
        for name in names:
            self.array_box.addItem(self.display_name(name), name)   # shown text, real name stored behind it

        # keep the user's choice across re-runs if that array still exists
        if self.current_scalars not in names:
            if "Pressure_Coefficient" in names:
                self.current_scalars = "Pressure_Coefficient"
            else:
                self.current_scalars = names[0] if names else None

        index = self.array_box.findData(self.current_scalars)
        if index >= 0:
            self.array_box.setCurrentIndex(index)
        self.array_box.blockSignals(False)
        self.array_box.show()
        self.array_box.raise_()

    def compute_clim(self, mesh, scalar_name, percentiles=(2, 98)):
        if mesh is None or not scalar_name or scalar_name not in mesh.point_data:
            return None
        if getattr(mesh, "n_points", 0) == 0:
            return None
        arr = np.asarray(mesh.point_data[scalar_name])
        if arr.ndim > 1:
            arr = np.linalg.norm(arr, axis=1)
        arr = arr[np.isfinite(arr)]
        if arr.size == 0:
            return None
        lo, hi = np.percentile(arr, percentiles)
        if hi > lo:
            return [float(lo), float(hi)]
        return None

    def get_current_scalar_bg_color(self):
        if self.mesh is not None and self.current_scalars and self.current_scalars in self.mesh.point_data:
            arr = np.asarray(self.mesh.point_data[self.current_scalars])
            arr = arr[np.isfinite(arr)] if arr.ndim == 1 else arr[np.all(np.isfinite(arr), axis=1)]
            if arr.size > 0:
                val = float(arr[0]) if arr.ndim == 1 else float(np.linalg.norm(arr[0]))
                return "white" if val >= 0 else "lightgray"
        return "white"

    def sync_state(self, state, redraw=True):
        self.keep_bg_normal = bool(getattr(state, "keep_bg_normal", True))
        if redraw and self.mesh is not None:
            self.draw()

    def draw(self, reset_camera=False):
        if self.mesh is None:
            return
        self.plotter.clear()

        in_slice = self.slice_axis is not None and self.surface_mesh is not None

        if in_slice and self.keep_bg_normal:
            self.plotter.set_background("lightgray")  # type: ignore
        elif self.keep_bg_normal:
            self.plotter.set_background("white")  # type: ignore
        else:
            self.plotter.set_background(self.get_current_scalar_bg_color())  # type: ignore

        bar_args = {
            "title": "",
            "vertical": False,
            "position_x": BAR_X,
            "position_y": BAR_Y,
            "width": BAR_LENGTH,
            "height": BAR_THICKNESS,
            "n_labels": 4,
            "fmt": "%.2f",
            "title_font_size": 14,
            "label_font_size": 12,
        }

        if in_slice and self.surface_mesh is not None:
            if in_slice and self.surface_mesh is not None and self.slice_axis is not None:
                idx = "xyz".index(self.slice_axis)
            origin = [0.0, 0.0, 0.0]
            origin[idx] = self.slice_value
            normal = [0.0, 0.0, 0.0]
            normal[idx] = 1.0

            field = self.mesh.slice(normal=normal, origin=origin)
            outline = self.surface_mesh.slice(normal=normal, origin=origin)

            if field.n_points > 0:
                if self.keep_bg_normal:
                    self.plotter.add_mesh(
                        field,
                        color="white",
                        reset_camera=reset_camera,
                        show_scalar_bar=False,
                    )
                else:
                    slice_clim = self.compute_clim(field, self.current_scalars, percentiles=(5, 95))
                    self.plotter.add_mesh(
                        field,
                        scalars=self.current_scalars,
                        cmap="coolwarm",
                        clim=slice_clim,
                        reset_camera=reset_camera,
                        scalar_bar_args=bar_args,  # type: ignore
                    )
            if outline.n_points > 0:
                self.plotter.add_mesh(outline, color="black", line_width=3)
            self.last_slice_bounds = outline.bounds if outline.n_points > 0 else field.bounds
            self.slice_tool.disable_picking()
        else:
            view_clim = self.compute_clim(self.mesh, self.current_scalars, percentiles=(2, 98))
            self.plotter.add_mesh(
                self.mesh,
                scalars=self.current_scalars,
                cmap="coolwarm",
                clim=view_clim,
                reset_camera=reset_camera,
                scalar_bar_args=bar_args,  # type: ignore
            )
            self.slice_tool.enable_picking()
        self.place_dropdown()

    def read_dataset(self, kind):
        # kind is "surface" or "volume": the files SU2 already wrote, so no new solve
        if self.visual_folder is None:
            return None
        path = self.visual_folder / f"{self.aircraft_name}_{kind}.vtu"
        if not path.exists():
            print("Expected file not found:", path)
            return None
        data = pv.read(path)
        return data if isinstance(data, pv.DataSet) else None

    def enter_slice(self, axis, value, focus_point=None):
        volume = self.read_dataset("volume")
        surface = self.read_dataset("surface")
        if volume is None or surface is None:
            return
        self.saved_camera = self.plotter.camera_position   # so Back returns to the same view
        self.mesh = volume
        self.surface_mesh = surface
        self.add_velocity()
        self.slice_axis = axis
        self.slice_value = value
        self.populate_dropdown()
        self.draw(reset_camera=True)

        if focus_point is not None:
            cx, cy, cz = focus_point
            r = 2.0  # half-width in meters around the clicked spot; adjust to taste
            frame = (cx - r, cx + r, cy - r, cy + r, cz - r, cz + r)
        else:
            frame = getattr(self, "last_slice_bounds", None) or surface.bounds

        if axis == "x":
            self.plotter.view_yz(bounds=frame)  # type: ignore
        elif axis == "y":
            self.plotter.view_xz(bounds=frame)  # type: ignore
        else:
            self.plotter.view_xy(bounds=frame)  # type: ignore
        self.plotter.enable_parallel_projection()  # type: ignore
        self.slice_tool.show_slice_controls(axis, value, surface.bounds)

    def set_slice_value(self, value):
        if self.slice_axis is None:
            return
        self.slice_value = value
        self.draw()                                    # same camera, only the cut moves

    def exit_slice(self):
        self.plotter.disable_parallel_projection()  # type: ignore
        self.surface_mesh = None
        if self.view_path is not None:
            self.load_vtu(self.view_path)              # puts the 3D view and its controls back
            if self.saved_camera is not None:
                self.plotter.camera_position = self.saved_camera
                self.plotter.render()

    def on_array_changed(self, index):
        name = self.array_box.currentData()            # the real array name stored behind the pretty text
        if not name or self.mesh is None:
            return
        self.current_scalars = name
        self.draw()                                    # camera is left alone

    def display_name(self, name):
        # "Pressure_Coefficient" -> "Pressure Coefficient", "Velocity" -> "Velocity (m/s)"
        label = name.replace("_", " ")
        unit = UNITS.get(name)
        return f"{label} ({unit})" if unit else label

    def place_dropdown(self):
        # Qt counts pixels down from the top, PyVista counts fractions up from the bottom,
        # so convert the bar's top edge into a pixel position and sit the dropdown above it.
        h = self.plotter.height()
        bar_top_from_bottom = h * (BAR_Y + BAR_THICKNESS)
        y = int(h - bar_top_from_bottom - 30)
        x = int(self.plotter.width() * BAR_X)
        self.array_box.move(x, y)

    def close(self):
        self.plotter.close()