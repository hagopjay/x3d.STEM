"""The pieces. Each one builds itself from a reduced case, can be posed at any moment of its shot, and names its carriers:
the objects whose geometry is the data, with the numbers that geometry has to match.

A carrier is {"object": name or [names], "kind": "mesh" | "lines", "truth": (n, 3) array in Blender's frame},
or for a density {"object": name of its grid too, "kind": "volume", "truth": values[z, y, x], "step": voxel size, "turn": matrix}.
"""

import importlib

NAMES = ["capsid", "compass", "storm", "bridge", "links", "flow", "drum", "cloud", "cell"]


def load(name):
    return importlib.import_module(f"pieces.{name}").Piece
