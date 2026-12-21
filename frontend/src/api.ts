import { useEffect, useState } from 'react';

export type Tono = 'hecho' | 'curso' | 'alerta' | 'pendiente';
export interface Estado { nombre: string; tono: Tono }
export interface Conteo extends Estado { cantidad: number }
export interface Proyecto { id: string; nombre: string; sector: string; modulos: string[]; corte: string; origen: string; total: number; unidad: string; avanceFisico: number | null }
export interface DatosSesion { usuario: string; organizacion: string; permisos: string[] }
export interface Proyectos { items: Proyecto[] }
export interface Resumen {
  avancePonderado: number | null;
  estados: Conteo[];
  nivel: string;
  paises: { id: string; nombre: string; total: number; avanceFisico: number | null; avancePonderado: number | null; estados: Conteo[] }[];
  presupuesto: { asignado: number; usado: number; moneda: string };
  visitas: { periodo: string; dias: { dia: number; cantidad: number }[] };
  porAprobar: { cantidad: number; titulo: string; detalle: string; fase: string };
  garantiasPorVencer: number;
  existenciasBajas: number;
  riesgos: number;
  umbrales: { diasPorVencer: number; existenciaMinima: number };
}
export interface Campo { etiqueta: string; valor: string | number | null }
export interface Fases { actual: string; numero: number; pasos: { nombre: string; estado: 'hecho' | 'actual' | 'pendiente' }[] }
export interface Fase { id: string; nombre: string; flujo: string; cantidad: number }
export interface Ordenes { total: number; pagina: number; paginas: number; fase: string | null; items: { id: string; lugar: string }[] }
export interface Orden { id: string; lugar: string; estado: Estado; prioridad: string; fases: Fases; activo: string | null; campos: Campo[]; historial: { fase: string; estado: string; fecha: string; por: string; motivo: string | null }[] }
export interface FlujoOrden {
  fase: string; cerrada: boolean;
  salidas: { id: string; nombre: string; atras: boolean; bloqueo: string | null }[];
  autorizacion: { fases: string[]; concedida: boolean; ultima: { concedida: boolean; por: string; fecha: string; referencia: string; motivo: string } | null };
}
export interface RecursosOrden {
  cerrada: boolean; cancelada: boolean; usa: { personal: boolean; inventario: boolean }; zona: string | null; desde: string;
  visitas: { id: string; persona: string; nombre: string; fecha: string; horario: string; estado: string; pendiente: boolean; motivo: string | null }[];
  reservas: { id: string; nombre: string; lugar: string; cantidad: number; estado: string; activa: boolean; motivo: string | null }[];
  materiales: { id: string; nombre: string; lugar: string; disponible: number; sinOrden: number; sugerido: boolean }[];
}
interface FilaInforme { id: string; nombre: string; total: number; estados: Conteo[]; avanceFisico: number | null; avancePonderado: number | null; asignado: number | null; usado: number | null; uso: number | null }
export interface FilaPanel extends FilaInforme { visitas: { nombre: string; cantidad: number }[] | null; piezas: { libres: number; apartadas: number } | null }
export interface Informe { nivel: string; unidad: string; moneda: string; costos: boolean; filas: FilaPanel[]; total: FilaInforme }
export interface Agenda {
  mes: string; corte: string; hay: boolean; nivel: string; meses: { mes: string; visitas: number }[]; dias: { dia: string; pendientes: number; hechas: number }[];
  lugares: { id: string; nombre: string }[]; personas: { id: string; nombre: string }[];
  puntos: { id: string; nombre: string; zona: string; lat: number; lon: number }[];
  items: { id: string; orden: string; dia: string; horario: string; persona: string; estado: string; pendiente: boolean; lugar: string; zona: string; punto: string | null }[];
}
export interface Trabajo {
  dia: string | null; dias: { dia: string; pendientes: number }[]; personas: { id: string; nombre: string }[]; atrasadas: { cantidad: number; dia: string } | null; total: number;
  items: { id: string; lugar: string; zona: string; fase: string; prioridad: string; estado: Estado; visita: { horario: string; persona: string; pendiente: boolean } | null }[];
}
export type Tema = 'evaluacion' | 'autorizacion' | 'fase' | 'equipo' | 'prueba' | 'evidencia' | 'visita';
export interface CierreOrden {
  lista: { tema: Tema; nombre: string; hecho: boolean }[];
  cerrada: boolean; enPruebas: boolean; faltan: string[]; propia: boolean; evidenciasMinimas: number; archivoMaximo: number;
  pruebas: { nombre: string; paso: boolean | null; por: string | null; nota: string | null }[];
  evidencias: { id: string; tipo: string; referencia: string; fecha: string; por: string | null; archivo: { nombre: string; bytes: number } | null }[];
  sustitucion: { bloqueo: string | null; hecha: boolean } | null;
}
export interface Anteriores { items: { id: string; serie: string; modelo: string; baja: string; motivo: string; orden: string; por: string; campos: Campo[]; garantia: Activo['garantia'] }[] }
export interface Candidatos { items: { id: string; nombre: string; impide: string | null; avisos: string[]; cerca: boolean }[] }
interface Opcion { id: string; nombre: string }
export interface Personal {
  items: { id: string; nombre: string; nivel: string; activa: boolean; horas: number; base: string | null; competencias: { nombre: string; vence: string | null; vigente: boolean }[]; visitas: number }[];
  bases: Opcion[];
}
export interface Inventario {
  items: { id: string; clave: string; lugarId: string; articulo: string; categoria: string; lugar: string; fisico: number; apartado: number; sinOrden: number; disponible: number; bajo: boolean }[];
  minimo: number; lugares: Opcion[]; articulos: Opcion[];
  movimientos: { id: string; tipo: string; articulo: string; lugar: string; cantidad: number; disponible: number; por: string; fecha: string; motivo: string }[];
}
export interface Costos {
  moneda: string; total: { asignado: number; previsto: number; usado: number; disponible: number; uso: number | null };
  lugares: { id: string; nombre: string; asignado: number; previsto: number; usado: number; uso: number | null }[];
  conceptos: { nombre: string; previsto: number; usado: number; cantidad: number }[]; cruce: { lugar: string; concepto: string; previsto: number; usado: number }[]; opciones: Opcion[];
  filtrados: number; pagina: number; paginas: number;
  items: { id: string; concepto: string; orden: string | null; lugar: string | null; previsto: number; usado: number | null; fecha: string; nota: string | null; anulado: string | null }[];
}
export type Nivel = 'Alto' | 'Medio' | 'Bajo';
export interface Riesgo {
  id: string; titulo: string; probabilidad: string; impacto: string; nivel: Nivel | null; mitigacion: string; responsable: string; estado: string;
  lugar: string | null; nombreLugar: string | null; cierre: { motivo: string; fecha: string } | null;
}
export interface Riesgos {
  total: number; abiertos: number; estados: string[]; probabilidades: string[]; impactos: string[]; lugares: Opcion[]; items: Riesgo[];
  matriz: { probabilidad: string; impacto: string; nivel: Nivel; cantidad: number }[];
}
export interface Evaluacion {
  evaluable: boolean; porDecidir: string | null; propia: boolean; recomendacion: string | null; faltan: string[]; pideInspeccion: boolean;
  regla: { resultado: string; fuente: string; ficticia: boolean } | null; decisiones: string[];
  evaluaciones: { id: string; decision: string; motivo: string; fecha: string | null; por: string | null; faltan: string[]; aprobacion: string | null; decidio: string | null; respuesta: string | null }[];
}
export interface Exploracion {
  total: number;
  estados: string[];
  activo: string | null;
  columnas: { nombre: string; items: { id: string; nombre: string; cantidad: number; estado?: Estado; seleccionado: boolean }[] }[];
  ruta: { id: string; nombre: string }[];
}
export interface Activo {
  id: string; tipo: string; estado: Estado; fases: Fases; orden: string | null; objetivo: string; campos: Campo[];
  garantia: { vigencia: string; vence: string | null; cobertura: string | null; autorizacion: string | null };
}

export interface ListaActivos {
  total: number; pagina: number; paginas: number; estados: string[];
  items: { id: string; serie: string; modelo: string; lugar: string; estado: Estado; objetivo: string }[];
}

export interface Cuenta { id: string; nombre: string; correo: string; rol: string; activa: boolean; propia: boolean; proyectos: string[]; ultimoAcceso: string | null; codigoVence: string | null }
export interface Cuentas { items: Cuenta[]; roles: { nombre: string; todos: boolean }[]; proyectos: Opcion[] }
export interface CodigoAcceso { id: string; codigo: string; vence: string }
export interface Actividad {
  total: number; pagina: number; paginas: number; acciones: Opcion[]; personas: Opcion[];
  items: { id: string; fecha: string; persona: string; accion: string; detalle: { etiqueta: string; valor: string }[] }[];
}

export type ValorCampo = string | number | boolean | null;
export interface CampoPlantilla {
  entidad: 'project' | 'asset' | 'order'; clave: string; etiqueta: string; fuente: string;
  tipo: 'text' | 'integer' | 'number' | 'money' | 'date' | 'boolean' | 'choice'; obligatorio: boolean; opciones: string[];
}
export interface FasePlantilla { codigo: string; nombre: string; siguientes: string[]; requiere_autorizacion: boolean }
export interface Definicion {
  nombre: string;
  config: {
    sector: string; unidad: string; tipo_activo: string; modulos: string[]; niveles: { clave: string; nombre: string }[]; nivel_sitio: string | null; prefijo_nombre: string;
    estados: { nombre: string; tono: Tono; terminado: boolean }[]; estado_programado: string; dias_por_vencer: number; existencia_minima: number;
    aprobacion: { fase: string; titulo: string; detalle: string } | null;
    cierre: { pruebas: string[]; evidencias: number };
  };
  campos: CampoPlantilla[];
  flujos: { nombre: string; estado: string | null; sustituye: boolean; fases: FasePlantilla[] }[];
}
export interface VersionPlantilla { codigo: string; version: number; publicada: boolean; definicion: Definicion }
export interface PlantillaResumen { codigo: string; nombre: string; borrador: number | null; proyectos: number; versiones: { version: number; sector: string; modulos: string[]; campos: CampoPlantilla[] }[] }
export interface ValoresActivo {
  serie: string; fabricante: string; modelo: string; ubicacion: string[]; prioridad: string; instalado: string | null; objetivo: string | null; atributos: Record<string, ValorCampo>;
}
export interface FormularioOrden { flujos: string[]; campos: CampoPlantilla[]; valores: { titulo: string; prioridad: string; atributos: Record<string, ValorCampo> } | null }
export interface FormularioActivo {
  tipo: string; niveles: string[]; modelos: { fabricante: string; nombre: string }[]; flujos: string[]; campos: CampoPlantilla[]; obligatorios: string[]; valores: ValoresActivo | null;
}

/** `campos` trae un mensaje por cada dato rechazado, para mostrarlo junto a su control. */
export class ErrorApi extends Error {
  readonly estado: number;
  readonly campos: Record<string, string>;
  constructor(estado: number, detalle: string, campos: Record<string, string> = {}) { super(detalle); this.estado = estado; this.campos = campos; }
}

const TERMINADA = 'sesion-terminada';
/** Avisa cuando el servidor deja de reconocer la sesión. Devuelve la función que cancela el aviso. */
export const alTerminarSesion = (fn: () => void) => { addEventListener(TERMINADA, fn); return () => removeEventListener(TERMINADA, fn); };

async function pedir<T>(ruta: string, opciones: RequestInit): Promise<T> {
  const r = await fetch('/api/v1' + ruta, { ...opciones, headers: { Accept: 'application/json', ...opciones.headers } }).catch((e: unknown) => {
    if (opciones.signal?.aborted) throw e;
    throw new ErrorApi(0, 'No hay conexión con el servidor.');
  });
  if (r.status === 204) return undefined as T;
  const cuerpo: unknown = await r.json().catch(() => null);
  if (r.status === 401 && ruta !== '/session') dispatchEvent(new Event(TERMINADA));
  if (!r.ok) {
    const e = cuerpo as { detalle?: string; campos?: Record<string, string> } | null;
    throw new ErrorApi(r.status, e?.detalle ?? (r.status >= 500 ? 'El servidor no está disponible en este momento.' : `El servidor respondió ${r.status}.`), e?.campos);
  }
  if (cuerpo === null) throw new ErrorApi(r.status, 'La respuesta del servidor no es válida.');
  return cuerpo as T;
}

export const enviar = <T = void>(metodo: 'POST' | 'PUT' | 'DELETE', ruta: string, cuerpo?: unknown) =>
  pedir<T>(ruta, { method: metodo, ...(cuerpo === undefined ? {} : { body: JSON.stringify(cuerpo), headers: { 'Content-Type': 'application/json' } }) });

/** Pide un archivo y lo entrega al navegador. Pasa por `fetch` para poder mostrar el error del servidor. */
export async function descargar(ruta: string) {
  const r = await fetch('/api/v1' + ruta).catch(() => { throw new ErrorApi(0, 'No hay conexión con el servidor.'); });
  if (r.status === 401) dispatchEvent(new Event(TERMINADA));
  if (!r.ok) throw new ErrorApi(r.status, ((await r.json().catch(() => null)) as { detalle?: string } | null)?.detalle ?? 'El servidor no está disponible en este momento.');
  const enlace = document.createElement('a'), url = URL.createObjectURL(await r.blob());
  enlace.href = url;
  enlace.download = decodeURIComponent(r.headers.get('Content-Disposition')?.split("''")[1] ?? 'datos.csv');
  enlace.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

const ACTUALIZAR = 'actualizar-datos';
/** Vuelve a pedir todo lo que no se pudo cargar. También ocurre solo al recuperar la conexión. */
export const actualizarTodo = () => dispatchEvent(new Event(ACTUALIZAR));

export interface Consulta<T> { datos?: T; error?: ErrorApi; cargando: boolean; reintentar: () => void; refrescar: () => void }

/** Pide una ruta de la API. Conserva los datos anteriores mientras llega la respuesta nueva. Con `null` no pide nada.
 *  `reintentar` empieza de cero; `refrescar` vuelve a pedir sin quitar lo que se ve. Si al refrescar no hay conexión, quedan
 *  los datos y el error a la vez: así no se pierde lo que alguien estaba escribiendo. */
export function useApi<T>(ruta: string | null): Consulta<T> {
  const [r, setR] = useState<{ ruta: string | null; datos?: T; error?: ErrorApi }>({ ruta: null });
  const [intento, setIntento] = useState(0);
  useEffect(() => {
    if (ruta === null) return;
    const c = new AbortController();
    pedir<T>(ruta, { signal: c.signal }).then(
      datos => { if (!c.signal.aborted) setR({ ruta, datos }); },
      (e: unknown) => {
        if (c.signal.aborted) return;
        const error = e instanceof ErrorApi ? e : new ErrorApi(0, String(e)), pasajero = error.estado === 0 || error.estado >= 500;
        setR(previo => pasajero && previo.ruta === ruta && previo.datos !== undefined ? { ...previo, error } : { ruta, error });
      },
    );
    return () => c.abort();
  }, [ruta, intento]);
  const fallo = !!r.error;
  useEffect(() => {
    if (!fallo) return;
    const otraVez = () => setIntento(n => n + 1), avisos = [ACTUALIZAR, 'online'];
    avisos.forEach(a => addEventListener(a, otraVez));
    return () => avisos.forEach(a => removeEventListener(a, otraVez));
  }, [fallo]);
  return { datos: r.datos, error: r.error, cargando: ruta !== null && r.ruta !== ruta, reintentar: () => { setR({ ruta: null }); setIntento(n => n + 1); }, refrescar: () => setIntento(n => n + 1) };
}

/** Arma la cadena de consulta sin los valores vacíos. */
export const consulta = (o: Record<string, string | number | null | undefined>) => {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(o)) if (v !== null && v !== undefined && v !== '') q.set(k, String(v));
  return q.size ? '?' + q : '';
};
