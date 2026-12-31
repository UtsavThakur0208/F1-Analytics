"""Execute the five notebooks, without saving large/stale notebook outputs.

Default: real Jupyter kernels via nbclient. In restricted environments that
cannot create kernel sockets, --cells uses isolated Python subprocesses and
IPython to execute the same code cells and validate notebook structure.
Notebook 02 regenerates processed tables from raw in either mode.
"""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

import nbformat

ROOT = Path(__file__).resolve().parents[1]


def cell_mode(path):
    from IPython.core.interactiveshell import InteractiveShell
    from IPython.utils.capture import capture_output
    import plotly.io as pio

    # Validate Plotly MIME generation while keeping large interactive outputs
    # out of the repository and terminal logs.
    pio.renderers.default = "plotly_mimetype"
    nb = nbformat.read(path, as_version=4)
    nbformat.validate(nb)
    shell = InteractiveShell.instance()
    for index, cell in enumerate(nb.cells):
        if cell.cell_type != "code":
            continue
        with capture_output() as captured:
            result = shell.run_cell(cell.source, store_history=False)
        if result.error_before_exec or result.error_in_exec:
            print(f"FAIL {path.name} cell {index + 1}\n{captured.stdout}\n{captured.stderr}")
            result.raise_error()
    print(f"PASS {path.name} (IPython code cells)", flush=True)


def kernel_mode(path):
    from nbclient import NotebookClient
    from jupyter_client import KernelManager

    nb = nbformat.read(path, as_version=4)
    nbformat.validate(nb)
    with tempfile.TemporaryDirectory(prefix="f1-nb-") as tmp:
        km = KernelManager(kernel_name="python3", connection_file=str(Path(tmp)/"connection.json"))
        km.kernel_spec.argv[0] = sys.executable
        NotebookClient(nb, timeout=180, km=km,
                       resources={"metadata": {"path": str(path.parent)}}).execute(cleanup_kc=True)
    print(f"PASS {path.name} (Jupyter kernel)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells", action="store_true", help="Execute cells using IPython subprocesses")
    parser.add_argument("--one", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.one:
        cell_mode(args.one)
        return
    for path in sorted((ROOT / "NoteBooks").glob("*.ipynb")):
        if args.cells:
            subprocess.run([sys.executable, str(Path(__file__).resolve()), "--one", str(path)],
                           cwd=path.parent, check=True)
        else:
            kernel_mode(path)


if __name__ == "__main__":
    main()
