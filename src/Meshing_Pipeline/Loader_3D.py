# Loads the user's Gmsh-made .su2 mesh and copies it into AADP's model folder.
from pathlib import Path
import shutil
from PySide6.QtWidgets import QFileDialog


def load_3D_Model():

    file, _ = QFileDialog.getOpenFileName(
        None,
        "Select Aircraft Mesh",
        "",
        "SU2 Mesh (*.su2)"
    )

    if not file:
        print("No aircraft model selected.")
        return None

    source = Path(file) # Gets Path Of The Users Loaded File

    if source.suffix.lower() != ".su2":
        print("AADP only accepts .su2 meshes. Mesh your model in Gmsh first.")
        return None

    print("Selected aircraft:", source)

    # AADP model folder
    project_folder = Path(__file__).parent.parent.parent
    model_folder = project_folder / "Assets" / "3D Models"

    model_folder.mkdir(parents=True, exist_ok=True)

    destination = model_folder / source.name

    # Copy the original model into AADP's model folder
    if source.resolve() != destination.resolve():
        shutil.copy2(source, destination)


    return destination