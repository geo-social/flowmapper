"""Data of the tutorial "Build a flow map in Python" (README.md, notebooks/tutorial_build_a_flow_map.ipynb).

The tutorial follows the video *Build a flow map* of FlowMapper.org (Help > Video Tutorials) step by step,
with the same data: moves between U.S. states from 1857 to 1872, traced in family trees.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Union

_DATA = Path(__file__).resolve().parent / "_data" / "tutorial_1857_1872"

#: The files of the tutorial and what they hold.
TUTORIAL_FILES = {
    "flows_1857_1872.csv": "flow table: origin, destination, number of moves",
    "nodes_1857_1872.csv": "node table: state, longitude, latitude, average moves per year",
    "states.geojson": "state boundaries",
    "labels_1880.geojson": "map labels: names of states and territories in 1880",
}


def tutorial_data(folder: Union[str, "os.PathLike[str]"] = "flowmapper_tutorial") -> Path:
    """Copy the tutorial's data files (:data:`TUTORIAL_FILES`) to ``folder`` and return its path.

    The folder is made when it does not exist. Files that are already there are kept, so your own
    changes to them are not lost. No connection is needed: the files are part of the package.
    """
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    for name in TUTORIAL_FILES:
        if not (out / name).exists():
            (out / name).write_bytes((_DATA / name).read_bytes())
    return out
