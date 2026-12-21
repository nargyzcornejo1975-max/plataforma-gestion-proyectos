# Etapa 0: auditoría, arquitectura y plan

Plataforma de Gestión de Proyectos y Activos (`project_operations`). Nombre provisional, sin marca comercial.

## 1. Qué se pudo leer

| Documento | Estado | Uso |
|---|---|---|
| `CineTech_Base_de_Datos_LATAM.xlsx` | Leído completo: 30 hojas | Fuente de datos ficticios del piloto |
| `CineTech_Documento_Maestro.docx` | Texto leído completo | Reglas y alcance del caso piloto |
| `Prompt_CineTech_Implementacion.txt` | Leído (versión anterior del encargo) | Contexto; lo sustituye el encargo actual |
| Especificaciones de la plataforma multisectorial | **No encontrado** | El alcance multisectorial se tomó del texto del encargo |

El libro tiene 26 tablas de dominio y 4 hojas de apoyo (Resumen, Diccionario, Validacion y START.HERE), que no se importan.

## 2. Auditoría del Excel

Comando: `node scripts/audit_xlsx.mjs <libro.xlsx>`. Son 128 comprobaciones propias, independientes de la hoja `Validacion`: 124 pasan y 4 marcan registros para revisar, explicados abajo.

| Total | Esperado | Calculado desde filas |
|---|---:|---:|
| Cines / salas / proyectores | 185 / 1,250 / 1,250 | 185 / 1,250 / 1,250 |
| Técnicos / ciudades / países | 32 / 16 / 5 | 32 / 16 / 5 |
| Transformados / en proceso / por sustituir / por diagnosticar | 750 / 200 / 180 / 120 | 750 / 200 / 180 / 120 |
| Avance físico | 60% | 750 / 1,250 = 60% |
| Presupuesto, MXN equivalentes | 262,203,000 | 262,203,000 |
| Gasto, MXN equivalentes | 121,550,721 | 121,550,721 |

- 26 claves primarias sin duplicados ni nulos y 39 relaciones sin referencias huérfanas.
- El diccionario coincide con las columnas reales de las 26 tablas.
- No hay solapes de técnicos, técnicos de otro país, stock negativo ni certificaciones vencidas al visitar.

### Filas por tabla

Paises 5, Ciudades 16, Cadenas 4, Cines 185, Salas 1,250, Modelos 6, Refacciones 5, Compatibilidad 6, Proyectores 1,250, Garantias 1,250, Diagnosticos 1,250, Proyectos 1, Proyecto_activos 1,250, Fases 17, Tecnicos 32, Certificaciones 64, Ordenes 1,250, Fases_hist 7,382, Asignaciones 852, Rutas 852, Paradas_ruta 852, Inventarios 25, Presupuestos 5, Costos 3,750, Evidencias 750, Riesgos 15.

### Discrepancias y cómo se tratan

Ningún dato de origen se corrige. Se importan tal cual y el reporte de carga las señala.

| Hallazgo | Importancia | Tratamiento propuesto |
|---|---|---|
| 469 equipos con garantía **Vencida** y autorización **«Sí (simulada)»** | Alta. Es justo la confusión que el encargo pide evitar | Guardar vigencia, cobertura y autorización en campos distintos. Importar como autorización heredada sin documento. No habilita trabajo nuevo |
| 227 de 852 visitas caen en sábado o domingo | Media | Importar. El calendario laboral se configura por organización; avisa, no bloquea el histórico |
| Los 750 cierres ocurren en febrero (709) y marzo (41); ninguno entre abril y junio | Media | Las tendencias del piloto serán planas. No usarlas para predecir |
| Los 1,130 diagnósticos tienen la misma fecha, 5 de enero de 2027 | Baja | Importar. No calcular productividad de diagnóstico |
| Cada ruta tiene una sola parada | Media | Es agenda, no ruta. No mostrar «ruta óptima» |
| 180 sustituciones están en la fase Aprobación con aprobación pendiente | Ninguna | Es coherente: la fase está en curso |
| 200 órdenes abiertas ya tienen gasto real de materiales | Baja | Interpretado como anticipo. Se conserva |


### Avance físico y avance ponderado

Son indicadores distintos y nunca comparten etiqueta.

- **Físico**: (transformados + sustituidos aceptados) / alcance aprobado = 60%.
- **Ponderado por fases cerradas**: 68.8%. T08 cerrada cuenta 1; T05 en curso, 0.5; T04 en curso, 0.375; S02 en curso, 0.125; D01, 0.

## 3. Separación entre plataforma y piloto

| Núcleo, igual para todos | Plantilla, datos configurables | Adaptador, código aislado |
|---|---|---|
| Organizaciones, proyectos, ubicaciones, activos, flujos, órdenes, costos | «Proyector cinematográfico», niveles país/ciudad/cine/sala, campos, fases, reglas de compatibilidad | Lectura de las 26 tablas `T_*` y su mapeo |

Regla verificable: las palabras cine, sala y proyector no aparecen en el código del núcleo. Solo existen en `adapters/projector_pilot/` y en los datos de la plantilla. Una prueba automática lo comprobará.

## 4. Mapeo de las 26 tablas

| Excel | Destino general | Nota |
|---|---|---|
| Paises, Ciudades, Cines, Salas | `locations` | Un solo árbol con `location_type` definido por plantilla |
| Cadenas | `partners` | Cliente o propietario del sitio |
| Modelos | `asset_models` | Vinculado a `asset_types` |
| Proyectores | `assets` | Horas, firmware y condición: campos de plantilla |
| Compatibilidad | `assessment_rules` | Regla versionada, marcada como ficticia |
| Diagnosticos | `assessments` + `approvals` | La decisión y la aprobación humana se separan |
| Garantias | `warranties` | Vigencia calculada; cobertura y autorización aparte |
| Proyectos | `projects` | Usa una `template_version` fija |
| Proyecto_activos | `project_assets` | Estado, prioridad, objetivo |
| Fases | `workflow_states` + `workflow_transitions` | Flujos Transformar, Sustituir y Diagnosticar |
| Ordenes | `work_orders` | |
| Fases_hist | `state_events` | Solo se agrega, nunca se edita |
| Tecnicos, Certificaciones | `people`, `person_skills` | |
| Asignaciones | `assignments` | Hora local convertida a UTC con zona IANA |
| Rutas, Paradas_ruta | `routes`, `route_stops` | Distancias marcadas como demostrativas |
| Refacciones, Inventarios | `stock_items`, `stock_levels` | «Disponible» se calcula |
| Presupuestos, Costos | `budgets`, `cost_entries` | Moneda original más equivalente |
| Evidencias | `evidence` | Solo metadatos: los PDF no existen |
| Riesgos | `risks` | |

Cada registro importado conserva su ID en `external_refs (organization_id, source, entity, external_id)`, con restricción única. Eso hace que reimportar actualice en lugar de duplicar.

## 5. Arquitectura

Monolito modular: React + TypeScript + Vite, FastAPI + Pydantic + SQLAlchemy, PostgreSQL + Alembic, Docker Compose.

```mermaid
flowchart LR
  UI[Interfaz React] -->|JSON /api/v1| API[FastAPI]
  API --> AUTH[Identidad y permisos]
  AUTH --> SRV[Servicios por módulo]
  SRV --> DB[(PostgreSQL)]
  SRV --> FS[Archivos de evidencia]
  IMP[Importador] --> SRV
  ADP[Adaptador del piloto] --> IMP
  TOK[Tokens de diseño] --> UI
```

Decisiones principales:

1. **Aislamiento por organización.** Toda tabla de negocio lleva `organization_id` y claves foráneas compuestas, de modo que la base impide enlazar datos de dos organizaciones.
2. **Campos configurables.** `field_definitions` describe tipo, obligatoriedad y opciones. Los valores van en JSONB y se validan en el servidor. Las relaciones y cantidades nunca van en JSONB.
3. **Plantillas con versión.** Una versión publicada no se edita. El proyecto la conserva hasta una migración explícita.
4. **Solapes de agenda.** Restricción `EXCLUDE` de PostgreSQL sobre persona y rango horario. Resiste solicitudes simultáneas.
5. **Existencias.** Libro de movimientos más `CHECK (reserved >= 0 AND reserved <= on_hand)`.
6. **Diseño separado.** Colores, letra y formas son variables CSS en un único archivo. La API no conoce la interfaz.

## 6. ERD general

```mermaid
erDiagram
  ORGANIZATIONS ||--o{ MEMBERSHIPS : tiene
  USERS ||--o{ MEMBERSHIPS : pertenece
  ROLES ||--o{ MEMBERSHIPS : define
  ORGANIZATIONS ||--o{ TEMPLATES : posee
  TEMPLATES ||--o{ TEMPLATE_VERSIONS : publica
  TEMPLATE_VERSIONS ||--o{ FIELD_DEFINITIONS : contiene
  TEMPLATE_VERSIONS ||--o{ WORKFLOWS : contiene
  WORKFLOWS ||--o{ WORKFLOW_STATES : contiene
  WORKFLOW_STATES ||--o{ WORKFLOW_TRANSITIONS : origen
  ORGANIZATIONS ||--o{ PORTFOLIOS : agrupa
  PORTFOLIOS ||--o{ PROJECTS : contiene
  TEMPLATE_VERSIONS ||--o{ PROJECTS : configura
  PROJECTS ||--o{ TASKS : planifica
  ORGANIZATIONS ||--o{ LOCATIONS : posee
  LOCATIONS ||--o{ LOCATIONS : contiene
  ASSET_TYPES ||--o{ ASSET_MODELS : clasifica
  ASSET_MODELS ||--o{ ASSETS : describe
  LOCATIONS ||--o{ ASSETS : ubica
  ASSETS ||--o| ASSETS : sustituye
  PROJECTS ||--o{ PROJECT_ASSETS : alcance
  ASSETS ||--o{ PROJECT_ASSETS : participa
  ASSETS ||--o{ ASSESSMENTS : evalua
  ASSETS ||--o{ WARRANTIES : cubre
  PROJECT_ASSETS ||--o{ WORK_ORDERS : genera
  PROJECTS ||--o{ WORK_ORDERS : incluye
  WORK_ORDERS ||--o{ STATE_EVENTS : registra
  WORK_ORDERS ||--o{ APPROVALS : requiere
  WORK_ORDERS ||--o{ EVIDENCE : adjunta
  WORK_ORDERS ||--o{ ASSIGNMENTS : agenda
  PEOPLE ||--o{ ASSIGNMENTS : atiende
  PEOPLE ||--o{ PERSON_SKILLS : acredita
  PEOPLE ||--o{ ROUTES : recorre
  ROUTES ||--o{ ROUTE_STOPS : ordena
  WORK_ORDERS ||--o{ ROUTE_STOPS : visita
  STOCK_ITEMS ||--o{ STOCK_LEVELS : existencia
  STOCK_LEVELS ||--o{ STOCK_MOVEMENTS : mueve
  WORK_ORDERS ||--o{ STOCK_RESERVATIONS : reserva
  STOCK_LEVELS ||--o{ STOCK_RESERVATIONS : aparta
  PROJECTS ||--o{ BUDGETS : planea
  PROJECTS ||--o{ COST_ENTRIES : gasta
  WORK_ORDERS ||--o{ COST_ENTRIES : imputa
  PROJECTS ||--o{ RISKS : vigila
  ORGANIZATIONS ||--o{ AUDIT_LOG : audita
  ORGANIZATIONS ||--o{ IMPORT_RUNS : importa
```

`WORK_ORDERS.project_asset_id` es opcional, y un proyecto puede tener solo tareas. Así funciona un proyecto digital sin activos ni rutas.

## 7. Pantallas

| Pantalla | Módulo | En las maquetas |
|---|---|---|
| Inicio y portafolio | 1 | Sí |
| Lista y detalle de proyecto: tablero, cronograma, flujo | 2 | Sí, una vista por propuesta |
| Activos y expediente | 4 | Sí |
| Orden en campo, móvil | 7 | Sí |
| Crear proyecto y constructor de plantillas | 2, 3 | Solo el acceso, en la propuesta D |
| Evaluación, aprobación y garantías | 5 | Pendiente |
| Personal, agenda y mapa | 6, 7 | Pendiente |
| Inventario, costos, riesgos y reportes | 8, 9 | Pendiente |
| Importaciones, usuarios, roles y auditoría | 10 | Pendiente |
| Acceso, vacío, carga, error y sin permisos | Todos | Pendiente |

Las pantallas pendientes se diseñan con la propuesta aprobada.

## 8. Plan corto

| Paso | Resultado comprobable | Depende de |
|---|---|---|
| 0 | Auditoría, modelo y trece propuestas de diseño | Hecho |
| 1 | Repositorio, migraciones, importador y carga reconciliada | Python y PostgreSQL instalados |
| 2 y 3 | API de proyectos, activos, órdenes, agenda e inventario con pruebas | Paso 1 |
| 4 | Interfaz definitiva conectada a la API | **Diseño aprobado** |
| 5 | Reportes y prueba de extremo a extremo | Pasos 3 y 4 |
| 6 | Tiendas y software creados sin cambiar código | Paso 4 |
| 7 | Seguridad, respaldos y despliegue | Paso 6 |

## 9. Limitaciones

- En este equipo no hay Python, PostgreSQL ni Docker. La Etapa 1 no se ha empezado y no existe ninguna API ni base de datos.
- Las maquetas no son la aplicación. Solo navegan entre Inicio, Proyectos y Activos; los demás controles son visuales.
- Los proyectos de tiendas y de software muestran cifras de ejemplo.
