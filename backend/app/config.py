"""Configuración leída del entorno o de backend/.env. Ningún secreto vive en el código."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")


def obligatorio(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta {nombre} en backend/.env")
    return valor


HORAS_SESION = int(os.environ.get("SESSION_HOURS", "8"))
