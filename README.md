# Andamio: plataforma de gestión de proyectos y activos

Aplicación web para planear y dar seguimiento a proyectos de campo: qué equipos hay que intervenir, quién va, cuándo, con qué material, cuánto cuesta y qué riesgos hay.

El núcleo no depende de un sector. El caso piloto es la modernización de 1,250 proyectores de cine en 5 países de Latinoamérica. El repositorio también incluye ejemplos de una cadena de tiendas y de un equipo de software.

> **Los datos son 100% ficticios.** No corresponden a ninguna empresa, cine ni fabricante real.

![Inicio: avance físico y ponderado del proyecto, y activos por país y estado](docs/capturas/inicio.jpg)

## Qué hace

| Módulo | Para qué sirve |
|---|---|
| Proyectos y plantillas | Crear proyectos de cualquier sector con sus niveles, campos, fases y reglas, sin cambiar código. |
| Activos | Inventario de equipos por lugar, con garantía, evaluación y sustitución. |
| Órdenes y flujo | Avance por fases, con aprobaciones, autorizaciones, evidencias y pruebas antes del cierre. |
| Agenda y campo | Visitas por persona y día, con mapa propio y una vista para el teléfono. |
| Inventario | Existencias por bodega: piezas libres, apartadas y movimientos. |
| Costos y riesgos | Presupuesto contra gasto real, y riesgos con su nivel calculado. |
| Reportes | Avance, presupuesto, visitas y piezas por lugar, con exportación a CSV. |
| Administración | Cuentas, roles y registro de actividad. |

## Cómo está hecho

- **Interfaz:** React 19, TypeScript y Vite, con estilos propios sin librerías de componentes.
- **Servidor:** FastAPI, SQLAlchemy y Alembic.
- **Base de datos:** PostgreSQL con seguridad por fila: cada organización solo ve sus datos.
- **Seguridad:** contraseñas con Argon2, sesiones con caducidad, y permisos por rol, proyecto y objeto que se validan en el servidor.
- **Importación:** importador genérico y un adaptador para el Excel del piloto. Simula antes de escribir, carga todo en una sola transacción y reporta las diferencias sin corregir el origen.
- **Pruebas:** 179 pruebas del servidor contra PostgreSQL, pruebas de conciliación de cifras y 10 recorridos automáticos en Chrome.
- **Respaldos:** copia, comprobación y restauración de la base.

La arquitectura, el mapeo de datos y la auditoría del piloto están en [docs/ETAPA_0.md](docs/ETAPA_0.md). El avance y las decisiones, en [docs/PROGRESS.md](docs/PROGRESS.md).

## Vistas

![Reportes: estado de los activos por país, con detalle del país elegido](docs/capturas/reportes.jpg)

![Agenda: visitas del mes por día y mapa de lugares](docs/capturas/agenda.jpg)

![Activos: inventario de equipos por lugar](docs/capturas/activos.jpg)

## Cómo ejecutarlo

Requisitos: Node.js, Python 3 y Windows. PostgreSQL portátil se prepara con un script.

1. `node scripts/pg.mjs preparar` instala la base local en el puerto 5433 y crea `backend/.env`.
2. En `backend/`, con un entorno de Python: `pip install -r requirements.txt` y `alembic upgrade head`.
3. `node scripts/api.mjs` inicia la API en http://127.0.0.1:8000. La documentación está en `/api/docs`.
4. En otra consola: `npm --prefix frontend install` y `npm --prefix frontend run dev`, y abre http://localhost:5173.

El Excel del piloto no se incluye. Sin él, se pueden cargar los ejemplos de otros sectores con `python -m ejemplos.cargar`. Los comandos completos están en la [guía técnica](docs/GUIA_TECNICA.md).

## Pendiente

- Publicarla en un servidor con HTTPS y respaldos automáticos.
- Empaquetarla con Docker.
- Permitir varias bodegas en un mismo país.
