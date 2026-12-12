"""Punto de entrada CLI para el ejecutable empaquetado."""

from src.runtime_env import configure_tesseract
from src.cli import main

if __name__ == "__main__":
    configure_tesseract()
    raise SystemExit(main())
