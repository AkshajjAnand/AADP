# MODEL_CONVERTER.PY
# Takes the .su2 mesh made in Gmsh, rotates it into the AADP/SU2 axes using the aircraft JSON,
# scales it to the real aircraft size, and writes it to Assets/Converted Mesh.
#
# AADP COORDINATE SYSTEM (same as SU2)
# +X = tail, -X = nose | +Y = right wing, -Y = left wing | +Z = up, -Z = down

from pathlib import Path
import numpy as np

MAX_SCALE_MISMATCH = 0.10
REQUIRED_MARKERS = ("aircraft", "farfield")


def _axis_index(axis):
    try:
        return {"x": 0, "y": 1, "z": 2}[str(axis).lower()]
    except KeyError:
        raise ValueError(f"Invalid axis '{axis}'. Expected x, y, or z.")


def _direction_value(direction, name):
    try:
        return {"positive": 1.0, "negative": -1.0}[str(direction).lower()]
    except KeyError:
        raise ValueError(f"{name} must be 'positive' or 'negative'. Got: {direction}")


def _compute_scaling_factors(length_extent, span_extent, target_length, target_span):
    if min(length_extent, span_extent, float(target_length), float(target_span)) <= 0:
        raise ValueError("Mesh extents, JSON length and JSON wingspan must all be greater than zero.")

    length_scale = float(target_length) / length_extent
    span_scale = float(target_span) / span_extent
    scale = (length_scale + span_scale) / 2.0      # one uniform scale keeps the shape undistorted
    mismatch = abs(length_scale - span_scale) / scale

    print(f"Nose To Tail Multiplier scale: {length_scale:.6f}")
    print(f"Wingspan Multiplier scale: {span_scale:.6f}")
    print(f"Scale mismatch: {mismatch * 100:.2f}%")

    if mismatch > MAX_SCALE_MISMATCH:
        raise ValueError(f"Scale mismatch {mismatch * 100:.1f}% (limit {MAX_SCALE_MISMATCH * 100:.0f}%). "
                         f"Aircraft extents in mesh: length {length_extent:.3f}, span {span_extent:.3f}. Check JSON axes.")
    return scale


def _build_axis_mapping(state):
    nose_to_tail_axis = _axis_index(state.nose_to_tail_axis)
    up = _axis_index(state.height_axis)
    if  nose_to_tail_axis == up:
        raise ValueError("nose_to_tail_axis and height_axis cannot be the same axis.")
    lat = ({0, 1, 2} - {nose_to_tail_axis, up}).pop()

    m = np.zeros((3, 3))
    m[0, nose_to_tail_axis] = -_direction_value(state.towards_nose, "towards_nose")   # source +axis toward nose -> AADP -X
    m[2, up] = _direction_value(state.towards_up, "towards_up")         # source +axis up -> AADP +Z
    m[1, lat] = 1.0 if np.cross(m[2], m[0])[lat] >= 0 else -1.0         # sign that keeps X cross Y = Z
    return m


def _read_su2(path):
    lines = Path(path).read_text().splitlines()

    ndime = [ln for ln in lines if ln.startswith("NDIME=")]
    if not ndime or int(ndime[0].split("=")[1]) != 3:
        raise ValueError("Mesh must be 3D (NDIME= 3).")

    ip = next(i for i, ln in enumerate(lines) if ln.startswith("NPOIN="))
    npoin = int(lines[ip].split("=")[1].split()[0])
    pts = np.fromstring("\n".join(lines[ip + 1: ip + 1 + npoin]), sep=" ").reshape(npoin, -1)   # x y z [index]

    markers, i = {}, ip + 1 + npoin
    while i < len(lines):
        if lines[i].startswith("MARKER_TAG="):
            count = int(lines[i + 1].split("=")[1])
            markers[lines[i].split("=")[1].strip()] = (i + 2, count)   # (first element line, element count)
            i += 2 + count
        else:
            i += 1
    return lines, ip, npoin, pts, markers


def convert_mesh(su2_path, state, output_folder):
    lines, ip, npoin, pts, markers = _read_su2(su2_path)

    missing = [m for m in REQUIRED_MARKERS if m not in markers]
    if missing:
        raise ValueError(f"Mesh is missing marker(s) {missing}; found {list(markers)}. "
                         "Check the physical group names in Gmsh.")

    mapping = _build_axis_mapping(state)
    if np.linalg.det(mapping) < 0:
        raise ValueError("Axis mapping is a mirror, not a rotation. Check the JSON axes.")

    xyz = pts[:, :3] @ mapping.T      # rotate every node into AADP axes

    # Node ids used by the aircraft surface elements (each line is: type n0 n1 n2 ...)
    first, count = markers["aircraft"]
    nodes = sorted({int(n) for ln in lines[first:first + count] for n in ln.split()[1:]})

    extent = np.ptp(xyz[nodes], axis=0)   # size of the aircraft alone, not the farfield box
    scale = _compute_scaling_factors(extent[0], extent[1], state.length, state.wingspan)

    pts[:, :3] = xyz * scale
    size = np.ptp(pts[nodes, :3], axis=0)
    print(f"aircraft: length (X) {size[0]:.3f} | span (Y) {size[1]:.3f} | height (Z) {size[2]:.3f}")

    name = "".join(c if c.isalnum() or c in " -_" else "_" for c in str(state.aircraft_name)).strip() or "aircraft"
    converted_mesh_path = Path(output_folder) / f"{name}_converted.su2"
    converted_mesh_path.parent.mkdir(parents=True, exist_ok=True)

    # Everything before and after the node list is copied unchanged
    fmt = " ".join(["%.16g"] * 3 + ["%d"] * (pts.shape[1] - 3))
    with open(converted_mesh_path, "w") as f:
        f.write("\n".join(lines[:ip + 1]) + "\n")
        np.savetxt(f, pts, fmt=fmt)
        f.write("\n".join(lines[ip + 1 + npoin:]) + "\n")

    print("Converted mesh exported to:", converted_mesh_path)
    return converted_mesh_path