"""The Python tutorial: runs the code of README.md and writes its figures and its notebook.

    python -m devtools.gen_tutorial             # docs/examples/tutorial_*.png and the notebook
    python -m devtools.gen_tutorial --check     # only report whether the notebook has the text of the README

The part of README.md between the ``tutorial`` markers is the only source. Edit the text and the code there
and run this again. The steps, the settings and the numbers follow the video "Build a flow map"
(FlowMapper repository, docs/tutorials/family_tree_1857_1872); tests/test_tutorial.py compares them.
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]
README = PKG / "README.md"
FIGURES = PKG / "docs" / "examples"
NOTEBOOK = PKG / "notebooks" / "tutorial_build_a_flow_map.ipynb"
INTRO = """# Tutorial: build a flow map in Python

This is the video tutorial of [FlowMapper.org](https://flowmapper.org) (*Help › Video Tutorials › Build a flow map*)
in code: the same data, the same steps and the same maps. You will calculate measures for each state, map the raw
flows, and then normalize them to find the ties that stand out.

You need only the package, `pip install flowmapper.org`. The data come with it. The same tutorial is on the
[package's page](https://pypi.org/project/flowmapper-org/)."""


def parts(text: str) -> list:
    """``(kind, text)`` of the tutorial, in order; kind is ``md``, ``python``, ``output`` or ``figure`` (a file name)."""
    body = re.search(r"<!-- tutorial:start.*?-->\n(.*?)<!-- tutorial:end -->", text, re.S).group(1)
    out = []
    for m in re.finditer(r"```(python|text)\n([\s\S]*?)```\n|!\[[^\]]*\]\((?:https:[^)\s]*/)?docs/examples/tutorial_([^)]+)\)\n|((?:(?!```|!\[)[^\n]*\n)+)", body):
        if m.group(1):
            out.append(("python" if m.group(1) == "python" else "output", m.group(2).strip("\n")))
        elif m.group(3):
            out.append(("figure", m.group(3)))
        elif m.group(4).strip():
            out.append(("md", m.group(4).strip("\n")))
    return out


def run(folder: Path, text: str) -> dict:
    """Run all code blocks in ``folder``; returns their variables."""
    env: dict = {"__name__": "tutorial"}
    back = os.getcwd()
    os.chdir(folder)
    try:
        for kind, code in parts(text):
            if kind == "python":
                exec(compile(code, "README.md tutorial", "exec"), env)  # noqa: S102 - our own README
    finally:
        os.chdir(back)
    return env


def cells(text: str) -> list:
    """``(cell type, source)`` of the notebook. A figure is shown by the cell that writes it; printed output is left out."""
    out = [("markdown", INTRO)]
    for kind, s in parts(text):
        if kind == "figure":
            i = max(i for i, c in enumerate(out) if c[0] == "code")
            out[i] = ("code", out[i][1] + f'\n\nfrom IPython.display import Image\nImage("{s}", width=900)')
        elif kind != "output":
            out.append(("code" if kind == "python" else "markdown", s))
    return out


def main(argv=None) -> int:
    import nbformat as nbf
    argv = sys.argv[1:] if argv is None else argv
    text = README.read_text(encoding="utf-8")
    source = cells(text)
    if "--check" in argv:
        nb = nbf.read(NOTEBOOK, 4)
        same = [(c.cell_type, c.source) for c in nb.cells] == source
        print("notebook has the text of the README" if same else "notebook differs: run python -m devtools.gen_tutorial")
        return 0 if same else 1

    from nbclient import NotebookClient
    from PIL import Image
    nb = nbf.v4.new_notebook()
    nb.cells = [(nbf.v4.new_code_cell if k == "code" else nbf.v4.new_markdown_cell)(s) for k, s in source]
    for i, c in enumerate(nb.cells):
        c["id"] = f"tutorial-{i:02d}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        NotebookClient(nb, timeout=300, kernel_name="flowmapper-org", resources={"metadata": {"path": tmp}}).execute()
        for kind, name in parts(text):
            if kind == "figure":
                with Image.open(Path(tmp) / name) as im:
                    im.convert("RGB").save(FIGURES / f"tutorial_{name}", optimize=True)
                print(name, (FIGURES / f"tutorial_{name}").stat().st_size)
    nb.metadata = {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                   "language_info": {"name": "python"}}
    for c in nb.cells:
        c.get("metadata", {}).pop("execution", None)
    nbf.write(nb, NOTEBOOK)
    print("wrote", NOTEBOOK, NOTEBOOK.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
