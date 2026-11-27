import os
import subprocess
import sys
import sysconfig
from importlib.metadata import version
from pathlib import Path


def test_installed_console_script_reports_package_version():
    script_name = "eatlas.exe" if os.name == "nt" else "eatlas"
    script = Path(sysconfig.get_path("scripts")) / script_name
    assert script.is_file(), f"Missing console script: {script}"

    result = subprocess.run(
        [script, "--version"], capture_output=True, check=False, text=True, timeout=10
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"eatlas, version {version('evidence-atlas')}"


def test_python_module_displays_help():
    result = subprocess.run(
        [sys.executable, "-m", "evidence_atlas", "--help"],
        capture_output=True,
        check=False,
        text=True,
        timeout=10,
    )

    assert result.returncode == 0, result.stderr
    assert "Usage:" in result.stdout
    assert "--version" in result.stdout
