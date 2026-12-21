# Progreso

## Hecho

- Excel leído completo y auditado: 128 comprobaciones, 124 correctas, 4 explicadas en `ETAPA_0.md`.
- Extractor de las tablas `T_*` a CSV, sin dependencias.
- Arquitectura, ERD, mapeo, pantallas y backlog.
- Trece propuestas de interfaz (A a M) y dos variantes de color de M: 67 maquetas, sin desbordes de página a 1360, 768 y 390 px en Chromium. Las vistas de campo se revisaron solo a 390 px.
- Diseño M (grafito) aprobado por el usuario el 2026-12-19.
- Base de la interfaz en `frontend/` (React, TypeScript, Vite) con Inicio, Proyectos y Activos. Compila sin errores de tipos. Revisada en Chromium a 1360, 1290, 1100, 768 y 390 px sin desbordes.
- PostgreSQL 17.12 portátil en `.pg/` (firma de EDB comprobada), solo accesible desde este equipo, puerto 5433. Dos usuarios: el dueño del esquema migra y la aplicación solo lee y escribe filas.
- Esquema general inicial: 40 tablas más la de Alembic, una migración que sube, baja y vuelve a subir. 34 tablas de negocio con seguridad por fila y claves foráneas que incluyen la organización.
- Importador genérico con adaptador del piloto: simulación, validación, transacción única e informe. Las 26 tablas coinciden en número de registros con el libro; la segunda carga da 0 altas y 0 cambios; sin avisos de conciliación.
- API real en `backend/` con inicio de sesión, permisos por rol y por proyecto, y el contrato que ya usaba la interfaz. 56 pruebas contra PostgreSQL. Las respuestas muestreadas son iguales a las que calcula por separado `frontend/dev/api.mjs` desde el Excel.
- Pantalla de acceso, cierre de sesión y vuelta al acceso cuando la sesión vence. Comprobado en Chromium a 1360 y 390 px.

## Pendiente

- B-01: no hay Docker Compose porque Docker no está instalado. El entorno se levanta con dos comandos (ver `docs/GUIA_TECNICA.md`).
- Al crear cada ruta de escritura hay que añadir su prueba de permisos y de acceso desde otra organización.
- Sin construir: cambio de organización para quien pertenece a varias, publicación en un servidor con HTTPS y respaldos automáticos.
- Tablas previstas sin crear, hasta que exista su función: carteras, tareas, traslados de existencias entre lugares.
- No se ha comprobado si «Andamio» está libre como marca o dominio.
- El ejemplo de bodega es una por lugar principal (país). Varias bodegas en un mismo país requerirían un tipo de lugar nuevo.

## Pendiente de decisión

- Ninguna.

## Bloqueado

- B-01 con Docker: requiere instalar Docker.
- El documento de especificaciones multisectoriales no se encontró en el equipo.

## Decisiones

| Fecha | Decisión | Reversible |
|---|---|---|
| 2026-12-18 | Nombre provisional y código interno `project_operations`, sin marca | Sí |
| 2026-12-18 | El diseño se aprueba antes de la interfaz definitiva | No aplica |
| 2026-12-18 | Los datos de origen no se corrigen; las discrepancias se reportan | Sí |
| 2026-12-18 | Tokens de diseño como variables CSS, separados de la API | Sí |
| 2026-12-18 | Segunda ronda de diseño a petición del usuario; la primera se conserva sin cambios | Sí |
| 2026-12-19 | Tercera ronda con los cuatro estilos pedidos por el usuario: modular contemporáneo, ingeniería avanzada, lujo tecnológico y futurista inmersivo | Sí |
| 2026-12-19 | Propuesta M: fusión de D y E con paletas formales, a petición del usuario. Se interpretó «4 y 5» como D y E | Sí |
| 2026-12-19 | El usuario eligió la paleta grafito y azul acero para la propuesta M. Las variantes azul y verde quedan solo como referencia | Sí |
| 2026-12-19 | El usuario aprobó la propuesta M como diseño definitivo. Personal, Riesgos y Administración se agrupan en el botón «Más» | Sí |
| 2026-12-19 | PostgreSQL portátil dentro del proyecto en lugar del servicio de Windows, a petición del usuario. No arranca con Windows | Sí |
| 2026-12-19 | Se retiró el servidor de desarrollo sin usuarios. Su cálculo se conserva solo como prueba de conciliación | Sí |
| 2026-12-19 | «Por vencer» son 30 días o menos, inclusive, según la hoja START_HERE del libro. Es configuración de la plantilla | Sí |
| 2026-12-19 | Cada fase avanza solo a la siguiente de su flujo: el libro trae la secuencia, no las transiciones | Sí |
| 2026-12-19 | La autorización para intervenir es un registro propio de cada orden, con persona, fecha y referencia. El texto de autorización importado con la garantía se muestra, pero no habilita trabajo | Sí |
| 2026-12-19 | Exigen autorización las fases T06 (Transformación) y S05 (Retiro), las primeras que tocan el equipo. Es configuración de la plantilla | Sí |
| 2026-12-19 | A la fase final de un flujo no se llega moviendo la orden, solo cerrándola (B-14) | Sí |
| 2026-12-19 | Los movimientos se fechan con el corte del proyecto; el instante real queda aparte en `created_at` | Sí |
| 2026-12-19 | Lo apartado en el Excel coincide, en los 25 pares de artículo y país, con las órdenes en T04, T05 y S02, pero el libro no dice qué unidad es de qué orden. No se inventan reservas: la persona toma una ya apartada para su orden y el disponible no cambia | Sí |
| 2026-12-19 | Superar las horas diarias de una persona o solapar visitas bloquea. Fin de semana, base en otro país, competencia vencida o fecha posterior al proyecto solo avisan | Sí |
| 2026-12-19 | Cancelar una orden es definitivo: libera visitas y material, y el activo puede abrir otra | Sí |
| 2026-12-19 | B-15 se hizo junto con B-23 y B-14: una orden de «Sustituir» no debe poder cerrarse sin registrar el equipo nuevo | No aplica |
| 2026-12-19 | Los archivos se guardan en PostgreSQL: heredan el aislamiento por organización, se confirman en la misma transacción y entran en el mismo respaldo. Si el volumen crece, se pasan a un almacén de objetos sin cambiar la API | Sí |
| 2026-12-19 | Quien registra las pruebas de una orden no puede cerrarla. Cierran Coordinación y Administración | Sí |
| 2026-12-19 | Volver de fase o sustituir el equipo obliga a repetir las pruebas | Sí |
| 2026-12-19 | El libro no define las pruebas de cierre. El piloto usa una genérica, «Funcionamiento», y una evidencia con archivo. Las referencias importadas no cuentan como archivo | Sí |
| 2026-12-19 | La vista de campo es el módulo Órdenes, no una aplicación aparte: las mismas reglas y componentes en teléfono y escritorio | Sí |
| 2026-12-19 | Las rutas de órdenes responden si el proyecto usa Proyectos u Órdenes | Sí |
| 2026-12-19 | La interfaz habla solo con `/api/v1`. Mientras no exista FastAPI responde una API de desarrollo; con `API_URL` se cambia a la real | Sí |
| 2026-12-19 | El avance ponderado cuenta solo fases cerradas: un equipo terminado vale 1 y los demás, el peso de la fase anterior a la suya. Los pesos son de la plantilla | Sí |
| 2026-12-19 | El mapa se dibuja con las coordenadas guardadas, sin proveedor externo, calles ni fronteras. No sale ningún dato del equipo | Sí |
| 2026-12-19 | Un proyecto sin activos avanza por órdenes, agrupadas por flujo. El estado de esas órdenes sale de su fase y no se guarda aparte | Sí |
| 2026-12-19 | La aprobación de evaluaciones y la sustitución exigen el módulo Activos en la plantilla | Sí |
| 2026-12-20 | Un costo equivocado se anula con su motivo; no se borra ni se edita lo previsto | Sí |
| 2026-12-20 | Los recorridos de la interfaz manejan el Chrome instalado desde Node, sin Playwright, para no descargar nada | Sí |
| 2026-12-20 | La contraseña la elige cada persona con un enlace de un solo uso; quien administra nunca la conoce | Sí |
| 2026-12-20 | Los respaldos se hacen desde la consola, no desde la web: la cuenta de la aplicación no tiene permiso para copiar ni crear bases | Sí |
| 2026-12-20 | Administración es de la organización y depende del permiso, no de los módulos del proyecto | Sí |
| 2026-12-19 | Exportar exige el mismo acceso que ver la pantalla, también para Consulta, y cada descarga queda en la auditoría | Sí |
| 2026-12-20 | El usuario aprobó el nombre «Andamio», el logo «Armadura» y el diseño en negro, blanco y naranja. Sustituye a la propuesta M | Sí |
| 2026-12-20 | Los contornos del mapa son un archivo de dominio público dentro del proyecto: ninguna ubicación sale del equipo | Sí |

## Próximo paso

Recibir y aplicar las observaciones del usuario. Lo previsto para el MVP está construido, salvo B-01 (Docker). Antes de la etapa 8 (B-25: sin conexión, rutas reales y conectores) falta decidir dónde se publica.

## Mapa de Agenda: clic y estilo «Noche» (completado, 2026-12-20)

- Corregido: al elegir un solo lugar, el mapa se acercaba tanto que quedaba en blanco. Ahora abarca al menos 12 grados y siempre se ven los países de alrededor.
- Un clic en un país con visitas elige sus lugares. «Ver todos los lugares» vuelve al mapa completo. Los estados no se pueden elegir: los contornos son solo de países.
- Estilo «Noche», elegido por el usuario entre tres propuestas: mar negro, tierra gris oscura, países con visitas un poco más claros, círculos naranjas y nombres en blanco. Sus colores están en `tokens.css` (`--mapa-*`).
- Los recorridos prueban el clic en un círculo y en un país. Para eso, el servidor de pruebas da coordenadas ficticias a las ciudades del ejemplo de tiendas.
- Comprobado: 10 recorridos en Chrome, 8 pruebas de la interfaz, la compilación y las pantallas del piloto a 1280, 390 y 320 px sin desbordes ni avisos de contraste. Antes del commit pasaron también las 179 pruebas del servidor.

## Diseño Andamio y paneles (completado, 2026-12-20)

- Identidad nueva en toda la plataforma, incluidos el acceso y el ícono de la pestaña.
- Reportes: cuatro cifras que cambian la gráfica (avance, presupuesto, visitas, piezas), detalle del lugar elegido y enlace a su pantalla. La selección queda en la dirección. Solo aparecen los temas de los módulos activos.
- Costos: reparto del presupuesto en usado, previsto sin usar y margen; tarjetas por lugar, que filtran los registros, o tabla de concepto por lugar.
- Inventario: búsqueda por clave o nombre sin distinguir acentos, tipo, y piezas libres, apartadas o todas; cuadro de pieza por bodega con detalle. «Agregar a bodega» admite piezas nuevas. No cambió la base de datos.
- Agenda: días en barras a la izquierda y mapa con contornos reales a la derecha. (El acercamiento se corrigió después; ver la sección del mapa.)
- API: `/report` añade visitas y piezas por lugar, `/costs` el cruce de lugar y concepto, y `/stock` la clave de la pieza y del lugar. Las cifras nuevas se comparan con SQL escrito aparte.
- Comprobado: 179 pruebas del servidor, 8 de conciliación, 10 recorridos en Chrome, y 12 pantallas a 1280, 390 y 320 px sin desbordes y con contraste de texto de 4.5 o más (salvo el texto dentro del mapa, que no se midió).
- Corregido de paso: con varios proyectos, el selector se salía de la pantalla a 320 px; los importes menores de un millón se veían como «0.0 M».

## Costos, Riesgos y recorridos automáticos (completado, 2026-12-20)

**Costos (`backend/app/costos.py`, migración `0008`):** presupuesto por lugar, costos con importe previsto y real, totales por lugar y concepto, filtros y CSV.

- «Usado» suma solo importes reales. Pasarse del presupuesto se muestra, no se impide.
- Un costo no se borra: se anula con motivo, deja de sumar en todas las pantallas y sigue a la vista.
- Si la orden tiene un activo, el costo toma el lugar de ese activo.

**Riesgos (`backend/app/riesgos.py`):** matriz de probabilidad por impacto, registro, edición, estados (Abierto, En atención, Cerrado) y CSV. El nivel se calcula, no se guarda. Inicio cuenta ahora solo los riesgos sin cerrar.

**Permisos:** Administración y Coordinación cambian costos y riesgos. Operación registra riesgos, pero no toca el dinero. Consulta solo lee.

**Recorridos (`frontend/e2e/`, `npm run test:e2e`):** ocho casos con Chrome oculto, la API y PostgreSQL reales, sobre la base de pruebas. Incluyen una orden desde que se crea hasta que la cierra otra persona, costos, riesgos, permisos de Consulta y diez pantallas a 320 y 390 px. No añaden dependencias.

**Probado:** 176 pruebas de pytest (8 nuevas), 8 de la interfaz y los 8 recorridos. Los totales de Costos y Riesgos del piloto coinciden con SQL escrito aparte. La base del usuario se respaldó y se comprobó la copia antes de migrarla.

**Límites:**

- Los recorridos necesitan Chrome. Con Edge no funcionan: se relanza y se pierde la conexión.
- Todo importe de un proyecto está en su moneda; no hay conversión.
- La escala de riesgo (tres niveles) es fija.
- No hay aviso automático cuando se supera el presupuesto.

## Etapa 7: respaldos y administración (completada, 2026-12-20)

**B-24, respaldos (`backend/respaldo.py`):**

- `crear` copia la base y, en el mismo instante, anota las filas y la huella de cada tabla. Después restaura la copia en una base temporal, la compara y la borra.
- Compara filas, contenido, columnas, restricciones, índices, políticas de seguridad y permisos. También comprueba que la cuenta de la aplicación no ve filas sin organización.
- `restaurar` siempre crea una base nueva; si ya existe, se niega. Si algo no coincide, borra lo que creó.
- Las sesiones, los enlaces de contraseña y los intentos fallidos no se copian.

**Administración (`backend/app/administracion.py`, migración `0007`):** cuentas, roles, proyectos visibles para Consulta y registro de actividad con filtros. Solo para el rol Administración.

- Quien administra no elige ni ve contraseñas. Entrega un enlace de un solo uso que vence en 48 horas; sirve para la primera contraseña y para recuperar el acceso. La base guarda solo su huella.
- Desactivar una cuenta cierra sus sesiones y solo afecta a esa organización. Nadie puede quitarse su propio rol, y dos cambios simultáneos no pueden dejar la organización sin quien administre.

**Probado:** 168 pruebas de pytest (19 nuevas) y 8 de la interfaz. En el navegador, con la base de pruebas: crear una cuenta, usar el enlace, entrar, cambiar proyectos, desactivar, activar y filtrar la actividad, sin desborde a 320 ni 390 px. La base del usuario se respaldó antes y después de migrar; las dos copias se restauraron iguales (45 tablas, 47,520 filas).

**Límites:**

- Las copias quedan en `.respaldos/`, en el mismo disco y sin cifrar. Para proteger contra la pérdida del equipo hay que llevarlas a otro lugar.
- No hay copia automática ni borrado de copias antiguas.
- El respaldo no incluye `backend/.env` ni `.pg/`. En otro equipo, `node scripts/pg.mjs preparar` crea los usuarios antes de restaurar. Eso no se probó en un segundo equipo.
- No hay envío de correo: el enlace se entrega a mano. Con `localhost` solo funciona en este equipo.
- Los roles son fijos; no se pueden crear ni editar. Tampoco se corrige el nombre o el correo de una cuenta.
- No se hizo una auditoría de seguridad externa ni se publicó la plataforma.

## Etapa 6: dos sectores más (completada, 2026-12-19)

**Antes, un cambio único en el núcleo.** Las tiendas ya cabían en una plantilla. El software no: toda orden exigía un activo y el avance solo contaba activos. La migración `0006` agrega a las órdenes título, prioridad y campos propios. Ese cambio es genérico; no nombra ningún sector.

**Después, solo datos.** `backend/ejemplos/tiendas.json` y `software.json` describen plantilla, proyecto, activos y órdenes. `backend/ejemplos/cargar.py` los crea por la API pública. Una prueba compara las columnas de la base antes y después: son las mismas.

- **B-19, tiendas:** 20 terminales y 15 órdenes; niveles País, Ciudad, Tienda y Caja; campos como lector y cifrado; flujos Actualizar y Reemplazar.
- **B-20, software:** 9 tareas, sin activos, inventario ni agenda. El menú muestra Inicio, Proyectos, Órdenes y Reportes, y las rutas de los demás módulos responden 404.
- Sin activos, la unidad de avance es la orden: «terminado» son las cerradas, y el informe agrupa por flujo. Las canceladas no cuentan.
- Pantalla para crear y editar una orden sin activo; el editor de plantillas admite campos de orden y oculta lo que solo sirve para activos.

**Probado:** 149 pruebas de pytest (9 nuevas) y 8 de la interfaz. Por la API, una terminal reemplazada y una tarea, las dos hasta el cierre con dos cuentas. En el navegador, con la base de pruebas: crear, editar y mover una tarea hasta el bloqueo por autorización, proyecto vacío, informe, ficha de terminal y editor. Sin desborde a 320 px en el inicio de software, el editor y la agenda de tiendas. Cargados en la base del usuario; una segunda carga no cambia nada.

**Corregido:** los cuadros de color de la leyenda de Inicio no se veían por un estilo de la Etapa 5.

**Límites:**

- Los datos de los dos proyectos son inventados y llevan «(demo)» en el nombre. No hay función para borrar un proyecto.
- Las tiendas no usan Inventario: las existencias se comparten por país en toda la organización y se mezclarían con las del piloto.
- Una tarea no tiene persona asignada: la asignación depende de Personal y sus visitas.
- El cierre de estas órdenes se probó por la API, no en pantalla. El editor se abrió, pero no se publicó desde él una plantilla sin activos.

## Etapa 5: panel, exportación y agenda (completada, 2026-12-19)

**Hecho, sin migración:**

- **B-18:** avance ponderado en Inicio, aparte del físico, y módulo Reportes con activos, los dos avances y presupuesto por lugar. Un denominador cero llega como nulo y se lee «No disponible».
- **B-21:** CSV de activos, órdenes, visitas e informe (`backend/app/informes.py`). El de activos usa la misma función que la lista, así que coincide en filtros y orden. El texto que una hoja de cálculo leería como fórmula se exporta como texto.
- **B-22:** módulo Agenda (`backend/app/agenda.py`): calendario mensual, mapa de referencia y lista, con filtros por persona y lugar. La pantalla dice que las posiciones no son viales.

**Probado:** 140 pruebas de pytest (9 nuevas) y 8 de la interfaz. Las cifras por país coinciden con SQL escrito aparte; las del panel, también con el cálculo en JavaScript desde el Excel. Total: 60 % físico y 68.8 % ponderado. En el navegador, con la base de pruebas: día, círculo del mapa, cambio de mes, mes vacío, dos exportaciones y una fallida por falta de red. Sin desborde a 320 px en Inicio, Activos, Agenda y Reportes; Agenda, también a 390 y 1280 px.

**Límites:**

- El informe muestra el estado actual, no el de una fecha pasada: no se guardan cortes anteriores.
- La agenda se consulta; las visitas se asignan desde su orden.
- Un lugar sin coordenadas sale en la lista y no en el mapa. No hay pantalla para registrarlas.
- Los CSV de órdenes y visitas no incluyen las canceladas.
- La cuenta de Consulta se probó en la API, no en estas pantallas. El CSV no se abrió en Excel.

## Etapa 4: interfaz y vista de campo (completada, 2026-12-19)

**Hecho (B-17):** el módulo Órdenes. Lista de trabajo por día y persona, con búsqueda por orden, equipo, serie o lugar, y una página por orden con lista de verificación, fase, autorización, visitas, evidencias, pruebas, cierre, equipo y material. Servidor en `backend/app/campo.py`; interfaz en `frontend/src/pages/Campo.tsx`, que reutiliza los componentes de escritorio. Sin migración.

**Hecho (B-16):** estados vacío, carga, error y sin permisos en todas las pantallas. Si la conexión falla al actualizar, se conservan los datos y lo escrito, con un aviso; al volver la red se actualiza solo.

**Comprobado en el navegador con la base de pruebas, a 390 px:**

- Una orden del piloto, de Programación a cerrada, con dos cuentas. El avance pasó de 60 % a 60.08 % (751 de 1,250).
- Red caída al enviar y después de guardar: no se pierde ni el texto ni la confirmación.
- Carga, error y reintento en siete pantallas; un proyecto vacío; una cuenta de Consulta en las pantallas y en los formularios que no puede usar.
- Sin desborde horizontal a 320, 390 y 1280 px en la vista de campo.

**Límites:**

- No se probó en un teléfono real. La interfaz solo escucha en este equipo y la sesión exige una conexión segura; hace falta publicarla con HTTPS.
- No funciona sin conexión (B-25): lo que no se envió no queda guardado si se cierra la página.
- Las cuentas no están enlazadas con las personas de la agenda. Cada quien elige su nombre en el filtro; no hay «mis visitas» automático.
- La sustitución de un equipo se probó en la etapa 3, no otra vez dentro de la vista de campo.

## Etapa 2: proyectos, plantillas y activos (completada, 2026-12-19)

**Hecho y probado con pytest (74 pruebas):** crear proyectos desde plantilla o desde cero, módulos activables, plantillas con borrador y versiones, alta y edición de activos con campos propios, series repetidas (409), filtros, orden, paginación, permisos, aislamiento y auditoría. Migración `0002`.

**Revisado en el navegador con la base de pruebas:**

- Crear proyecto, clave repetida, proyecto sin activos y módulo inactivo.
- Registrar y editar un activo, serie repetida, lugar nuevo, columnas y lista con orden y páginas.
- Editor de plantillas: campos, opciones, niveles, fases, error del servidor, salida con cambios sin guardar, publicar y crear versión.
- Piloto: 1,250 activos, 60 % de avance físico y 46.4 % del presupuesto, igual que antes.
- A 390 px, diez pantallas sin desborde horizontal.

El editor, la edición y el piloto se comprobaron simulando clics y leyendo contenido y medidas; hubo pocas capturas y de baja resolución.

**No construido:** pasar un proyecto a una versión nueva de su plantilla, renombrar lugares, cambiar módulos de un proyecto creado, protección ante ediciones simultáneas, Docker, administración de usuarios, respaldos y pruebas automáticas de interfaz. Reimportar el Excel sobrescribe lo editado en los registros del piloto. Los filtros de la lista de activos se calculan en Python.

## Etapa 3: flujo de trabajo (completada, 2026-12-19)

### Primer incremento: B-09, B-10 y B-11 (2026-12-19)

**Hecho:** evaluar un activo con la regla de su modelo, aprobar o rechazar la evaluación, abrir una orden, autorizar o retirar la intervención y mover la orden de fase con historial. Migración `0003`, `backend/app/flujo.py`, `frontend/src/components/flujo.tsx` y rol nuevo «Operación».

- Sin regla, con un dato ausente o no comparable, por debajo del mínimo o sin inspección, la evaluación queda pendiente y dice qué falta.
- Nadie aprueba su propia evaluación: lo impiden la API (403) y una restricción de la base.
- Aprobar una evaluación pasa la orden y el activo a la primera fase del flujo decidido.
- Salto no permitido, fase ya movida por otra persona, orden cerrada o requisito ausente: 409. Cada movimiento guarda quién, cuándo y por qué.
- `manage.py importar` se niega a revertir trabajo hecho en la plataforma, salvo con `--sobrescribir`.

**Probado:** 91 pruebas de pytest (16 nuevas, dos con peticiones simultáneas) y 8 de la interfaz. En el navegador, con la base de pruebas: evaluación pendiente y completa, aprobación con otra cuenta, una orden desde diagnóstico hasta pruebas con el bloqueo por autorización, regla nueva, orden nueva y editor de plantillas. El rechazo y la retirada de la autorización se probaron solo en la API.

**Límites:**

- Las órdenes se detienen antes de la fase final; el cierre llegó en el tercer incremento.
- La evaluación aprobada se exige en una sola fase por plantilla (S02 en el piloto). Un activo registrado directamente en «Transformar» puede avanzar sin evaluación, aunque no sin autorización.
- Desde la pantalla se crea la primera regla de un modelo, pero no se edita ni se le agregan mínimos como el de firmware. Las reglas del piloto son ficticias.
- El resguardo de la importación no detecta la edición de activos hecha en la Etapa 2.

### Segundo incremento: B-12 y B-13 (2026-12-19)

**Hecho:** asignar personal a una orden con fecha y horario local, cancelar visitas, reservar y liberar material, cancelar una orden y los módulos Personal (lista y alta) e Inventario (existencias, entradas y movimientos). Migración `0004`, `backend/app/recursos.py`, `frontend/src/components/recursos.tsx`.

- Dos visitas de la misma persona que se solapan: 409, también si llegan a la vez o están en zonas horarias distintas. Lo decide una restricción de la base.
- El stock no queda negativo: el límite va en el propio `UPDATE` y en una restricción `CHECK`.
- `stock_movements` guarda cada cambio con su saldo y no admite edición ni borrado.
- La fecha y el estado «Programada» de una orden se calculan a partir de sus visitas.
- Operación puede reservar material; asignar personal, registrar entradas y cancelar órdenes corresponde a Coordinación y Administración.

**Probado:** 108 pruebas de pytest (17 nuevas, cinco con peticiones simultáneas) y 8 de la interfaz. En el navegador, con la base de pruebas: asignar con aviso, cancelar visita, reservar una unidad ya apartada, liberar, cancelar la orden, registrar una entrada y registrar a una persona. Sin desborde horizontal a 338 px; Personal, también a 1280 px.

**Límites:**

- El flujo no exige visita ni material para avanzar de fase.
- No se exige una competencia concreta: el libro no dice cuál necesita cada trabajo. Solo se avisa si alguna venció.
- Una visita empieza y termina el mismo día.
- No se puede editar ni dar de baja a una persona, registrar competencias, dar salida manual a material ni trasladarlo entre lugares. El consumo lo hace el cierre (tercer incremento).
- Con `--sobrescribir`, reimportar devuelve las existencias a las del archivo aunque haya reservas activas.

### Tercer incremento: B-23, B-14 y B-15 (2026-12-19)

**Hecho:** evidencias con archivo, pruebas, cierre de la orden, marcar una visita como realizada y sustitución de un activo. Migración `0005`, `backend/app/cierre.py`, `frontend/src/components/cierre.tsx`. La plantilla define las pruebas, el mínimo de evidencias y qué flujos terminan con un activo nuevo.

- Archivos: PDF, JPG, PNG o WebP de hasta 10 MB. El tipo se reconoce por los primeros bytes y debe coincidir con la extensión. Se descargan siempre como adjunto, con permiso del proyecto, y cada descarga queda en la auditoría. No se pueden editar ni borrar.
- Cierre: exige la fase previa al final, evaluación aprobada, autorización vigente, equipo nuevo si el flujo sustituye, pruebas aprobadas, evidencias y ninguna visita pendiente. Al cerrar cambia el avance físico y el material reservado sale del inventario.
- Sustitución: el equipo nuevo ocupa el mismo lugar en el proyecto, así que el total no cambia. El anterior queda con fecha de baja, conserva ficha, garantía y evaluaciones, y se ve desde el nuevo.

**Corregido:**

- Las pruebas solo podían ejecutarse una vez después del segundo incremento: con personas sin base, la migración `0004` no se puede deshacer. La base de pruebas ahora se vacía antes. En una base con esos datos, deshacer `0004` sigue fallando sin cambiar nada.
- Editar y sustituir un activo a la vez podían esperarse mutuamente. Ahora bloquean en el mismo orden.

**Probado:** 126 pruebas de pytest, dos ejecuciones seguidas, y 8 de la interfaz. En el navegador, con la base de pruebas y dos cuentas: archivo falso rechazado, subida, descarga, prueba sin explicación, cierre de OT-00019 (750 a 751 terminados), sustitución, ficha del equipo anterior y editor de plantillas. Sin desborde a 338 y 1280 px.

**Límites:**

- No hay antivirus: reconocer el tipo no garantiza que un archivo sea inofensivo.
- Los archivos hacen crecer la base y sus respaldos.
- Una evidencia equivocada no se puede anular; solo se agrega otra.
- Una orden cerrada no se puede reabrir, y una sustitución no se puede deshacer.
- El cierre no registra costos reales.
- El equipo nuevo no trae garantía: todavía no hay pantalla para registrarla.
