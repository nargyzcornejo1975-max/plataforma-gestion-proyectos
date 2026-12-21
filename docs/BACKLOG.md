# Backlog priorizado

P0 es imprescindible para el MVP, P1 es el incremento siguiente y P2 es evolución.

| ID | Prioridad | Etapa | Historia | Criterio de aceptación |
|---|---|---|---|---|
| B-01 | P0 | 1 | Levantar el entorno con un comando | Con el repositorio limpio, `docker compose up` deja activos API y base; `/health` y `/ready` responden 200 |
| B-02 | P0 | 1 | Esquema general con migraciones | `alembic upgrade head` y `downgrade base` funcionan; ninguna tabla del núcleo menciona el sector |
| B-03 | P0 | 1 | Importar el piloto | Simulación previa sin escribir; carga en una transacción; conteos iguales en las 26 tablas; segunda carga con 0 altas |
| B-04 | P0 | 1 | Iniciar sesión | Contraseña con hash; sesión con vencimiento; 401 sin sesión |
| B-05 | P0 | 1 | Aislar organizaciones | Leer o escribir un objeto de otra organización devuelve 404; hay pruebas para cada recurso |
| B-06 | P0 | 2 | Crear proyecto desde plantilla o desde cero | Se elige versión y módulos; un módulo inactivo no aparece ni responde |
| B-07 | P0 | 2 | Definir campos y flujos | Un campo obligatorio vacío devuelve 422 con el nombre del campo; publicar crea una versión nueva |
| B-08 | P0 | 2 | Gestionar activos y ubicaciones | Serie repetida devuelve 409; hay filtros, orden y paginación |
| B-09 | P0 | 3 | Evaluar un activo | Sin regla o sin dato, queda pendiente; nadie aprueba su propia evaluación |
| B-10 | P0 | 3 | Separar vigencia, cobertura y autorización | Una garantía vigente sin autorización no habilita la intervención |
| B-11 | P0 | 3 | Mover una orden de fase | Salto no permitido devuelve 409; se registra quién, cuándo y por qué |
| B-12 | P0 | 3 | Asignar personal | Dos solicitudes simultáneas para el mismo horario: una entra y la otra recibe 409 |
| B-13 | P0 | 3 | Reservar material | El stock nunca queda negativo; cancelar libera la reserva |
| B-14 | P0 | 3 | Cerrar una orden | Sin pruebas, evidencia o aprobación no cierra; al cerrar cambia el avance |
| B-15 | P0 | 3 | Sustituir un activo | El anterior se conserva dado de baja y enlazado al nuevo |
| B-16 | P0 | 4 | Interfaz con el diseño aprobado | Los datos llegan de la API; hay estados vacío, carga, error y sin permisos |
| B-17 | P0 | 4 | Vista de campo móvil | El flujo de una orden se completa a 390 px de ancho |
| B-18 | P0 | 5 | Panel reconciliado | 60% total y cifras por país iguales a SQL; un denominador cero muestra «no disponible» |
| B-19 | P0 | 6 | Proyecto de tiendas | Campos y fases propios, creado sin cambiar código ni esquema |
| B-20 | P0 | 6 | Proyecto de software | Sin activos, inventario ni rutas; el menú se adapta |
| B-21 | P1 | 5 | Exportar a CSV | Respeta los filtros y los permisos activos |
| B-22 | P1 | 5 | Agenda y mapa | Indica que la posición es de referencia y no vial |
| B-23 | P1 | 3 | Evidencias con archivo | Valida tipo y tamaño; la descarga exige permiso |
| B-24 | P1 | 7 | Respaldo y restauración | Restauración probada en una base limpia |
| B-25 | P2 | 8 | Trabajo sin conexión, rutas reales, conectores | Se define después del MVP |
