"""Configuracion del entorno en tiempo de ejecucion (Tesseract embebido)."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _candidate_dirs(base_dir: Path | None = None) -> list[Path]:
    if base_dir is not None:
        return [base_dir / "tesseract", base_dir]
    if not getattr(sys, "frozen", False):
        return []
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "tesseract")
    exe_dir = Path(sys.executable).resolve().parent
    candidates.append(exe_dir / "_internal" / "tesseract")
    candidates.append(exe_dir / "tesseract")
    return candidates


def configure_tesseract(base_dir: Path | None = None) -> Path | None:
    """Si la app corre empaquetada, apunta TESSDATA_PREFIX al tessdata del bundle.

    Devuelve la carpeta de tessdata usada, o ``None`` si no hay bundle.
    En modo no empaquetado no modifica el entorno.
    """
    if base_dir is None and not getattr(sys, "frozen", False):
        return None

    for candidate in _candidate_dirs(base_dir):
        tessdata_dir = candidate / "tessdata"
        if (tessdata_dir / "eng.traineddata").is_file():
            os.environ["TESSDATA_PREFIX"] = str(tessdata_dir)
            return tessdata_dir
    return None
