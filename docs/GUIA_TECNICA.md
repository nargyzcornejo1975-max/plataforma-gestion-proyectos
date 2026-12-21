# Plataforma de Gestión de Proyectos y Activos (`project_operations`)

Plataforma multisectorial. El proyecto de proyectores es solo el primer piloto. Esta guía reúne las reglas de diseño, la arquitectura y los comandos.

## Reglas

- Nombre «Andamio» y logo «Armadura», autorizados por el usuario el 2026-12-20. Viven en `frontend/src/components/Marca.tsx` y `frontend/public/icono.svg`. No cambiarlos sin autorización.
- Diseño aprobado: negro, blanco y naranja; los grises solo acompañan. Sobre naranja, texto negro; el naranja no se usa como color de texto sobre blanco. Colores y tipografía solo en `frontend/src/styles/tokens.css`. Estado en `docs/PROGRESS.md`.
- El núcleo no menciona cine, sala ni proyector. Eso vive en la plantilla del piloto y en `adapters/projector_pilot/`.
- Los totales del piloto sirven para reconciliar. Nunca se escriben como constantes en API ni interfaz.
- No corregir los datos del Excel: importar y reportar.
- Vigencia, cobertura y autorización de garantía son tres datos distintos.
- Avance físico y avance ponderado son dos indicadores distintos.
- Las distancias del Excel son demostrativas, no viales.
- Todo acceso se valida en el servidor por organización, proyecto y objeto.
- No declarar hecho algo que no se ejecutó.

## Arquitectura prevista

Monolito modular: React + TypeScript + Vite, FastAPI + SQLAlchemy, PostgreSQL + Alembic. Detalle en `docs/ETAPA_0.md`.

- `backend/app/tables.py`: toda tabla de negocio se crea con `negocio()`. Una tabla nueva necesita su política RLS en la migración; `test_rls_en_cada_tabla` lo comprueba.
- `backend/app/importador.py` es genérico; lo que depende del Excel va en `backend/adapters/projector_pilot/`.
- `backend/app/flujo.py`: evaluaciones, autorizaciones y fases. Bloquea siempre primero el activo y después la orden. Qué fase exige aprobación o autorización lo dice la plantilla, no el código.
- `backend/app/recursos.py`: personal, visitas, reservas y cancelación de órdenes. Después del activo y la orden se bloquean la persona y la existencia, en ese orden. Una existencia solo cambia en `_mover()`, que además anota el movimiento.
- `backend/app/cierre.py`: evidencias, pruebas, sustitución y cierre. `_requisitos()` reúne todo lo que pide el cierre; un requisito nuevo va ahí y aparece solo en la lista de verificación. La sustitución bloquea el activo en el proyecto antes del candado de la organización, igual que editar.
- Un proyecto sin el módulo Activos trabaja con órdenes de título propio. `Proyecto.usa_activos` decide qué cuenta el avance y `estado_orden()` da su estado.
- `backend/ejemplos/`: proyectos de otros sectores en JSON. Se crean solo por la API; si uno no cabe, falta algo genérico en el núcleo.
- `backend/app/administracion.py`: cuentas y actividad. `users`, `memberships` y `roles` no tienen RLS: toda consulta a ellas filtra por la organización de la sesión. Los cambios pasan por `_bloquear()`.
- `backend/respaldo.py`: copia y restauración. Una tabla nueva con credenciales o fichas de acceso va en `SIN_FILAS`.
- `backend/app/costos.py` y `riesgos.py`: un costo anulado (`void_reason`) no suma; toda consulta nueva que sume `cost_entries` debe excluirlo. El nivel de un riesgo se calcula en `nivel()`.
- `frontend/e2e/`: recorridos en el navegador. Buscan por el texto visible: si cambias un botón o una etiqueta, cambia también el recorrido.
- `backend/app/campo.py`: lista de trabajo por día y persona. Solo lee.
- `backend/app/agenda.py` e `informes.py`: agenda, informe por lugar y CSV. Solo leen, y cada exportación se audita. Todo CSV sale por `_csv()`, que neutraliza fórmulas, y usa la misma consulta que su pantalla.
- `frontend/src/components/piezas.tsx`: toda consulta se dibuja con `Carga`, que resuelve carga, error, permisos y datos desactualizados.
- `frontend/src/components/graficas.tsx`: barras, columnas, leyendas y franja de cifras. Naranja para lo principal, negro para lo siguiente y gris para el resto; el rojo (`--error`, tono `peligro`) solo avisa de un problema.
- `frontend/src/components/contornos.json`: países de Natural Earth (dominio público), generado con `scripts/contornos.mjs`. El mapa no consulta ningún servicio externo.
- Si cambia una respuesta de la API, cambia también `frontend/src/api.ts` y `frontend/dev/api.mjs`, que sirve de conciliación.

## Comandos disponibles hoy

Arrancar: `node scripts/api.mjs` (inicia PostgreSQL y la API en http://127.0.0.1:8000; documentación en `/api/docs`) y, en otra consola, `npm --prefix frontend run dev`. La cuenta de demostración está en `backend/.env`.

- Si se detiene la API junto con todo su árbol de procesos, también se detiene el PostgreSQL que ella inició. Para evitarlo, iniciar antes PostgreSQL con `node scripts/pg.mjs iniciar`.
- `node scripts/pg.mjs preparar | iniciar | detener | estado`: PostgreSQL portátil, puerto 5433.
- En `backend/`, con el Python de `~/.venvs/project-operations`: `alembic upgrade head`, `python manage.py importar [--simular] [--sobrescribir]`, `python manage.py crear-usuario CORREO NOMBRE [--rol ROL]` y `python -m pytest tests` (vacía solo la base de pruebas).

- En `backend/`, con la API en marcha: `python -m ejemplos.cargar [tiendas] [software]`. No cambia un proyecto que ya existe.
- En `backend/`: `python respaldo.py crear | comprobar ARCHIVO | restaurar ARCHIVO --base NOMBRE`. Haz una copia antes de migrar la base real.
- `node scripts/audit_xlsx.mjs <libro.xlsx>`: auditoría.
- `node scripts/extract_xlsx.mjs <libro.xlsx> data/csv`: tablas a CSV.
- `node design/build.mjs <libro.xlsx>`: regenera las maquetas.
- `node design/serve.mjs`: maquetas en http://localhost:4173.
- En `frontend/`: `npm install`, `npm run dev` (http://localhost:5173, necesita la API), `npm test`, `npm run build` y `npm run test:e2e` (necesita Chrome y PostgreSQL en marcha; no a la vez que pytest, porque comparten la base de pruebas). Las pruebas necesitan `LIBRO_XLSX` en `frontend/.env.local`; ver `.env.example`.

## Mantenimiento

Actualizar `docs/PROGRESS.md` al cerrar cada incremento.
