"""Punto de entrada de la interfaz grafica."""

from src.runtime_env import configure_tesseract
from src.gui import main

if __name__ == "__main__":
    configure_tesseract()
    main()
