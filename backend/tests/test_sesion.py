from sqlalchemy import select, text, update

from app import tables as t
from app.db import transaccion
from app.seguridad import huella
from app.sesion import COOKIE
from conftest import CLAVE, entrar

S = "/api/v1/session"


def test_sin_sesion_todo_responde_401(anonimo):
    for r in ["", "/PRG-2027/summary", "/PRG-2027/phases", "/PRG-2027/orders", "/PRG-2027/orders/OT-00001", "/PRG-2027/assets/PRJ-MX-00001", "/PRG-2027/locations"]:
        assert anonimo.get("/api/v1/projects" + r).status_code == 401, r
    assert anonimo.get(S).status_code == 401


def test_la_clave_y_la_ficha_no_se_guardan_en_claro(ana):
    ficha = ana.cookies[COOKIE]
    with transaccion() as c:
        assert c.scalar(select(t.users.c.password_hash).where(t.users.c.email == "a@example.test")).startswith("$argon2id$")
        guardadas = c.scalars(select(t.sessions.c.token_hash)).all()
    assert ficha not in guardadas and huella(ficha) in guardadas


def test_cookie_protegida(anonimo):
    r = anonimo.post(S, json={"correo": " A@Example.test ", "clave": CLAVE})
    cookie = r.headers["set-cookie"].lower()
    assert (r.json()["usuario"], r.json()["organizacion"]) == ("Ana", "Org A") and "projects.read" in r.json()["permisos"]
    assert all(x in cookie for x in ["httponly", "secure", "samesite=strict"])


def test_error_igual_si_el_correo_no_existe(anonimo):
    a = anonimo.post(S, json={"correo": "a@example.test", "clave": "incorrecta"})
    b = anonimo.post(S, json={"correo": "fantasma@example.test", "clave": "incorrecta"})
    assert (a.status_code, a.json()) == (b.status_code, b.json()) == (401, {"detalle": "El correo o la contraseña no coinciden."})


def test_cerrar_sesion_la_invalida_en_el_servidor(orgs, anonimo):
    c = entrar("a@example.test")
    ficha = c.cookies[COOKIE]
    assert c.delete(S).status_code == 204
    anonimo.cookies.set(COOKIE, ficha)
    assert anonimo.get(S).status_code == 401


def test_sesion_vencida_y_usuario_desactivado(orgs):
    c = entrar("a@example.test")
    with transaccion() as x:
        x.execute(update(t.sessions).where(t.sessions.c.token_hash == huella(c.cookies[COOKIE])).values(expires_at=text("now() - interval '1 second'")))
    assert c.get(S).status_code == 401
    c = entrar("consulta@example.test")
    activar = lambda v: update(t.users).where(t.users.c.email == "consulta@example.test").values(active=v)
    with transaccion() as x:
        x.execute(activar(False))
    assert c.get(S).status_code == 401
    with transaccion() as x:
        x.execute(activar(True))


def test_bloqueo_tras_varios_intentos(anonimo):
    for _ in range(5):
        assert anonimo.post(S, json={"correo": "nadie@example.test", "clave": "mala"}).status_code == 401
    assert anonimo.post(S, json={"correo": "nadie@example.test", "clave": CLAVE}).status_code == 429
    with transaccion() as c:
        c.execute(t.login_failures.delete())


def test_un_dato_invalido_no_devuelve_la_clave(anonimo):
    r = anonimo.post(S, json={"correo": "a", "clave": "secreto-visible"})
    assert r.status_code == 422 and "correo" in r.json()["detalle"] and "secreto" not in r.text
