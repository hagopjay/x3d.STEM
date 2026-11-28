"""Load the x3d-blender-io add-on from a source checkout as package `x3dio` (no install). X3D_BLENDER_IO=/path/to/x3d-blender-io/source"""
import importlib.util, os, sys
def load_addon():
    src = os.environ.get("X3D_BLENDER_IO", "/home/user/x3d-blender-io/source")
    spec = importlib.util.spec_from_file_location("x3dio", os.path.join(src, "__init__.py"), submodule_search_locations=[src])
    m = importlib.util.module_from_spec(spec); sys.modules["x3dio"] = m; spec.loader.exec_module(m); return m
