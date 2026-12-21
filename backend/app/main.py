"""Aplicación. Los errores tienen siempre la misma forma: {"detalle": "..."}."""
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as ErrorHttp

from . import administracion, agenda, campo, cierre, constructor, costos, flujo, informes, proyectos, recursos, registro, riesgos, sesion
from .db import transaccion
from .errores import REPETIDOS, ErrorDatos

log = logging.getLogger("project_operations")
app = FastAPI(title="project_operations", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.include_router(sesion.rutas, prefix="/api/v1")
for modulo in (proyectos, registro, flujo, recursos, cierre, campo, agenda, informes, costos, riesgos, constructor, administracion):
    app.include_router(modulo.rutas, prefix="/api/v1")


@app.middleware("http")
async def cabeceras(request: Request, call_next):
    # Se rechaza antes de leerlo. El margen cubre lo que crece un archivo al viajar en Base64.
    largo, tope = request.headers.get("content-length", "0"), cierre.MAXIMO * 4 // 3 + 4096 if request.url.path.endswith("/evidence") else 1024 * 1024
    if "transfer-encoding" in request.headers or not largo.isdigit():
        return JSONResponse({"detalle": "La petición debe indicar su tamaño."}, 411)
    if int(largo) > tope:
        return JSONResponse({"detalle": f"El archivo supera el máximo de {cierre.MAXIMO // 1024**2} MB." if tope > 1024 * 1024 else "La petición es demasiado grande."}, 413)
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Cache-Control"] = "no-store"  # Son datos de una organización: ningún intermediario debe guardarlos.
    return r


@app.exception_handler(ErrorHttp)
def error_http(_, e):
    return JSONResponse({"detalle": "No encontrado." if e.detail == "Not Found" else e.detail}, e.status_code, headers=e.headers)


@app.exception_handler(RequestValidationError)
def error_datos(_, e):
    # Solo el nombre del campo: devolver el valor recibido podría exponer una contraseña.
    propios = [str(x["ctx"]["error"]) for x in e.errors() if x["type"] == "value_error"]  # Mensajes escritos por nosotros.
    otros = {".".join(map(str, x["loc"][1:])): "Revisa este dato." for x in e.errors() if x["type"] != "value_error"}
    detalle = " ".join(propios) or "Revisa estos datos: " + ", ".join(sorted({str(x["loc"][-1]) for x in e.errors()})) + "."
    return JSONResponse({"detalle": detalle, "campos": otros}, 422)


@app.exception_handler(ErrorDatos)
def error_campos(_, e):
    return JSONResponse({"detalle": e.detalle, "campos": e.campos}, 422)


@app.exception_handler(IntegrityError)
def error_base(_, e):
    if e.orig.sqlstate not in ("23505", "23P01"):  # Valor repetido u horario solapado. Cualquier otro caso es un fallo nuestro.
        return error_interno(_, e)
    campo, detalle = REPETIDOS.get(e.orig.diag.constraint_name, ("", "Ya existe un registro con esos datos."))
    return JSONResponse({"detalle": detalle, "campos": {campo: detalle} if campo else {}}, 409)


@app.exception_handler(Exception)
def error_interno(_, e):
    log.exception("Error no controlado", exc_info=e)
    return JSONResponse({"detalle": "Ocurrió un error en el servidor."}, 500)


@app.get("/health")
def salud():
    return {"estado": "activo"}


@app.get("/ready")
def listo():
    try:
        with transaccion() as c:
            c.execute(text("SELECT version_num FROM alembic_version")).one()
    except SQLAlchemyError:
        raise HTTPException(503, "La base no está disponible.") from None
    return {"estado": "listo"}
