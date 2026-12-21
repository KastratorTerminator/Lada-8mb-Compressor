"""
Native Windows Launcher for 8MB Video Compressor.
Forwards CLI arguments and file paths to app.py.
"""

import os
import shutil
import subprocess
import sys


def find_python() -> str:
    # 1. Standard PATH
    which_py = shutil.which("python.exe")
    if which_py and os.path.exists(which_py):
        return which_py

    # 2. Look in common AppData Python locations
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        py_dir = os.path.join(local_app_data, "Programs", "Python")
        if os.path.exists(py_dir):
            for folder in os.listdir(py_dir):
                candidate = os.path.join(py_dir, folder, "python.exe")
                if os.path.exists(candidate):
                    return candidate

    return "python.exe"


def main():
    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(sys.executable)
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))

    app_py = os.path.join(base_dir, "app.py")
    if not os.path.exists(app_py):
        print(f"[ERROR] Cannot locate core script: {app_py}")
        input("Press Enter to exit...")
        sys.exit(1)

    python_bin = find_python()
    cmd = [python_bin, app_py] + sys.argv[1:]

    # Run in app's base_dir so relative imports work
    ret = subprocess.call(cmd, cwd=base_dir)
    sys.exit(ret)


if __name__ == "__main__":
    main()
