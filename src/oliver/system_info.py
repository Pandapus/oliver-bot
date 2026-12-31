"""Facts about this PC that help choose good defaults. Contains nothing personal."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path

LLAMA_FOLDERS = (
    "~/.local/bin",
    "~/bin",
    "~/llama.cpp/build/bin",
    "~/llama.cpp",
    "/usr/local/bin",
    "/usr/bin",
    "/opt/llama.cpp/bin",
    "/opt/llama.cpp",
    "/snap/bin",
    "/home/linuxbrew/.linuxbrew/bin",
)


def _run(*command: str) -> str:
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def operating_system() -> str:
    try:
        return platform.freedesktop_os_release()["PRETTY_NAME"]
    except (OSError, AttributeError, KeyError):
        return platform.platform(terse=True)


def graphics() -> str:
    nvidia = _run("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader")
    if nvidia:
        return "; ".join(nvidia.splitlines())
    cards = [
        line.split(": ", 1)[-1]
        for line in _run("lspci").splitlines()
        if "VGA" in line or "3D controller" in line or "Display controller" in line
    ]
    for file in sorted(Path("/sys/class/drm").glob("card*/device/mem_info_vram_total")):
        try:
            cards.append(f"{int(file.read_text()) // 1024**2} MiB graphics memory")
        except (OSError, ValueError):
            continue
    return "; ".join(cards) or "Not detected"


def memory() -> str:
    try:
        total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (AttributeError, ValueError, OSError):
        return "Not detected"
    return f"{total / 1024**3:.0f} GB"


def llama_server() -> str:
    found = shutil.which("llama-server")
    if not found:
        folders = [os.path.expanduser(folder) for folder in LLAMA_FOLDERS]
        found = shutil.which("llama-server", path=os.pathsep.join(folders))
    if not found:
        return "Not found in the usual places"
    # The home folder usually contains the owner's name.
    home = os.path.expanduser("~")
    return "~" + found[len(home):] if found.startswith(home + os.sep) else found


def collect() -> dict[str, str]:
    return {
        "System": operating_system(),
        "Desktop": os.environ.get("XDG_SESSION_TYPE", "unknown"),
        "Graphics": graphics(),
        "Memory": memory(),
        "llama-server": llama_server(),
    }
