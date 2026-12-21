"""Where the installed app keeps its parts and its data."""

import os
import sys
from pathlib import Path

# True inside the Windows build made by PyInstaller.
FROZEN = getattr(sys, "frozen", False)
WINDOWS = os.name == "nt"


def install_dir() -> Path:
    """The folder of the installed program, with the OCR and model engine beside it."""
    if FROZEN:
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """This user's own folder for the model, the window profile and updates."""
    custom = os.environ.get("ANONIMIZATOR_DATA")
    if custom:
        folder = Path(custom)
    elif WINDOWS and os.environ.get("LOCALAPPDATA"):
        folder = Path(os.environ["LOCALAPPDATA"]) / "Anonimizator"
    else:
        folder = Path.home() / ".anonimizator"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def bundled_tesseract() -> Path | None:
    program = install_dir() / "tesseract" / ("tesseract.exe" if WINDOWS else "tesseract")
    return program if program.is_file() else None


def llama_server() -> Path | None:
    """The model engine shipped with the Windows build, beside the program."""
    if not FROZEN:
        return None  # a developer's copy uses Ollama
    program = install_dir() / "llama" / ("llama-server.exe" if WINDOWS else "llama-server")
    return program if program.is_file() else None
