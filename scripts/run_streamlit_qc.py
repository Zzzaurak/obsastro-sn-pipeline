#!/usr/bin/env python3
"""Launch the Streamlit spectral-QC app."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
APP_PATH = PROJECT_ROOT / "apps" / "spectral_qc_app.py"


def main() -> int:
    if importlib.util.find_spec("streamlit") is None:
        print(
            "Streamlit is not installed in this Python environment. "
            "Update astro_env with: conda env update -f envs/environment_astro_env.yml",
            file=sys.stderr,
        )
        return 1

    env = os.environ.copy()
    pythonpath = str(PROJECT_ROOT)
    existing = env.get("PYTHONPATH", "")
    if existing:
        pythonpath = pythonpath + os.pathsep + existing
    env["PYTHONPATH"] = pythonpath
    env.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "matplotlib"))

    cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(APP_PATH),
        "--server.address",
        "127.0.0.1",
    ] + sys.argv[1:]
    return subprocess.run(cmd, cwd=PROJECT_ROOT, env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main())
