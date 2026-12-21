"""Crea proyectos de ejemplo a partir de un archivo JSON, solo con la API pública.

Todo pasa por HTTP, sin acceso a las tablas: si un sector nuevo exigiera tocar el código o el esquema, este programa no podría crearlo.
Uso, con la API en marcha: python -m ejemplos.cargar tiendas software
"""
import json
import sys
from pathlib import Path

V = "/api/v1"


def leer(nombre: str) -> dict:
    return json.loads((Path(__file__).parent / f"{nombre}.json").read_text(encoding="utf-8"))


def _pedir(api, metodo: str, ruta: str, cuerpo=None) -> dict:
    r = api.request(metodo, V + ruta, json=cuerpo)
    if r.status_code >= 400:
        raise SystemExit(f"{metodo} {ruta}: {r.status_code} {r.text}")
    return r.json()


def cargar(api, d: dict) -> dict | None:
    """Plantilla publicada, proyecto, activos y órdenes. Devuelve None, sin tocar nada, si el proyecto ya existe."""
    clave = d["proyecto"]["clave"]
    if any(p["id"] == clave for p in _pedir(api, "GET", "/projects")["items"]):
        return None
    codigo = _pedir(api, "POST", "/templates", {"nombre": d["plantilla"]["nombre"]})["codigo"]
    _pedir(api, "PUT", f"/templates/{codigo}/draft", d["plantilla"])
    _pedir(api, "POST", f"/templates/{codigo}/publish")
    _pedir(api, "POST", "/projects", {**d["proyecto"], "modulos": d["plantilla"]["config"]["modulos"], "plantilla": {"codigo": codigo, "version": 1}})
    base = f"/projects/{clave}"
    for a in d["activos"]:
        _pedir(api, "POST", base + "/assets", a)
    for o in d["ordenes"]:
        orden = _pedir(api, "POST", base + "/orders", {k: v for k, v in o.items() if k != "pasos"})["id"]
        for _ in range(o["pasos"]):
            f = _pedir(api, "GET", f"{base}/orders/{orden}/flow")
            sigue = next((s for s in f["salidas"] if not s["atras"] and not s["bloqueo"]), None)
            if sigue is None:  # Falta una autorización: la concede una persona, no este programa.
                break
            _pedir(api, "POST", f"{base}/orders/{orden}/moves", {"desde": f["fase"], "hasta": sigue["id"], "motivo": "Avance de ejemplo"})
    return {"proyecto": clave, "activos": len(d["activos"]), "ordenes": len(d["ordenes"])}


def main() -> int:
    import httpx

    from app.config import obligatorio  # Solo para leer la cuenta de demostración de backend/.env.
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=30) as api:
        r = api.post(V + "/session", json={"correo": obligatorio("DEMO_EMAIL"), "clave": obligatorio("DEMO_PASSWORD")})
        if r.status_code != 200:
            raise SystemExit(f"No se pudo iniciar sesión: {r.status_code}")
        api.headers["Cookie"] = r.headers["set-cookie"].split(";")[0]
        try:
            for nombre in sys.argv[1:] or ["tiendas", "software"]:
                print(nombre, cargar(api, leer(nombre)) or "ya existe, no se cambió nada")
        finally:
            api.delete(V + "/session")
    return 0


if __name__ == "__main__":
    sys.exit(main())
