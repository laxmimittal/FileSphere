# Open.py
import os
import subprocess
import sys

def open_file(path):
    """
    Cross-platform helper to open a file/folder with the OS default application.
    Put this file (Open.py) in the same directory as main.py/dashboard.py.
    """
    if not path:
        return
    try:
        if sys.platform.startswith("darwin"):
            subprocess.call(["open", path])
        elif os.name == "nt":
            os.startfile(path)  # Windows
        else:
            subprocess.call(["xdg-open", path])
    except Exception:
        # fallback: try subprocess.run
        try:
            if os.name == "nt":
                os.startfile(path)
            elif sys.platform.startswith("darwin"):
                subprocess.run(["open", path])
            else:
                subprocess.run(["xdg-open", path])
        except Exception:
            # silently ignore for now
            pass
