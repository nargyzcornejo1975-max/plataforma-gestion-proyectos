import { createContext, useContext, type ReactNode } from 'react';
import { Link } from 'react-router';
import type { Activo, Campo, Consulta, Estado as TEstado, Fases } from '../api';
import { actualizarTodo } from '../api';
import { porcentaje, valor } from '../formato';
import { Icono } from './Icono';
import { useSesion } from './Sesion';

export const Estado = ({ de }: { de: Omit<TEstado, 'tono'> & { tono: TEstado['tono'] | 'peligro' } }) => <span className={`estado ${de.tono}`}><i />{de.nombre}</span>;

export const Progreso = ({ valor: v, nombre }: { valor: number | null; nombre: string }) => (
  <div className="progreso" role="img" aria-label={`${nombre}: ${porcentaje(v, 1)}`}>
    <i style={{ width: `${Math.min(1, Math.max(0, v ?? 0)) * 100}%` }} />
  </div>
);

export function Anillo({ valor: v, children }: { valor: number | null; children: ReactNode }) {
  const r = 94, vuelta = 2 * Math.PI * r, arco = { cx: 103, cy: 103, r, fill: 'none', strokeWidth: 18 };
  return (
    <div className="anillo">
      <svg width="206" height="206" viewBox="0 0 206 206" aria-hidden="true">
        <circle {...arco} stroke="var(--primario-encima)" />
        <circle {...arco} stroke="var(--acento)" strokeDasharray={`${vuelta * (v ?? 0)} ${vuelta}`} transform="rotate(-90 103 103)" />
      </svg>
      <div>{children}</div>
    </div>
  );
}

export const Pasos = ({ fases }: { fases: Fases }) => (
  <div>
    <p><b>{fases.actual}</b>, fase {fases.numero} de {fases.pasos.length}</p>
    <ol className="pasos">
      {fases.pasos.map((p, i) => (
        <li key={p.nombre} className={p.estado} title={p.nombre} aria-current={p.estado === 'actual' ? 'step' : undefined}>
          <span aria-hidden="true">{p.estado === 'hecho' ? <Icono nombre="listo" lado={13} /> : i + 1}</span>
          <span className="solo-lector">{p.nombre}: {p.estado}</span>
        </li>
      ))}
    </ol>
  </div>
);

export const Ficha = ({ campos }: { campos: Campo[] }) => (
  <dl className="ficha">{campos.map(c => <div key={c.etiqueta}><dt>{c.etiqueta}</dt><dd>{valor(c.valor)}</dd></div>)}</dl>
);

/** Vigencia, cobertura y autorización son tres datos distintos: ninguno se deduce de otro. */
export const Garantia = ({ de }: { de: Activo['garantia'] }) => <Ficha campos={[
  { etiqueta: 'Vigencia', valor: de.vigencia },
  { etiqueta: 'Vence', valor: de.vence },
  { etiqueta: 'Cobertura', valor: de.cobertura },
  { etiqueta: 'Autorización según la garantía', valor: de.autorizacion },
]} />;

export const CrearProyecto = () => useSesion().puede('projects.write') && <Link className="boton" to="/nuevo-proyecto"><Icono nombre="mas" />Crear proyecto</Link>;

/** Solo donde las órdenes no nacen de un activo. */
export const CrearOrden = ({ p }: { p: { ruta: string; modulos: string[] } }) => useSesion().puede('orders.write') && !p.modulos.includes('activos') && <Link className="boton" to={p.ruta + '/ordenes/nueva'}><Icono nombre="mas" />Crear orden</Link>;

export const Paginas = ({ de, ir }: { de: { pagina: number; paginas: number }; ir: (n: number) => void }) => de.paginas > 1 && (
  <div className="paginas">
    <button type="button" className="boton segundo" disabled={de.pagina <= 1} onClick={() => ir(de.pagina - 1)}>Anterior</button>
    <span className="chico">Página {de.pagina} de {de.paginas}</span>
    <button type="button" className="boton segundo" disabled={de.pagina >= de.paginas} onClick={() => ir(de.pagina + 1)}>Siguiente</button>
  </div>
);

export const Mensaje = ({ titulo, children }: { titulo: string; children?: ReactNode }) => (
  <section className="mensaje"><h2>{titulo}</h2>{children}</section>
);

// Si una pantalla ya avisó, las partes que contiene no repiten el aviso.
const Avisado = createContext(false);

/** Resuelve carga, falta de permiso, error y datos de la misma forma en todas las pantallas. */
export function Carga<T>({ de, children }: { de: Consulta<T>; children: (datos: T) => ReactNode }) {
  const avisado = useContext(Avisado);
  // El contenido ocupa siempre la misma posición: si apareciera en otra, React lo montaría de nuevo y borraría lo escrito.
  if (de.datos !== undefined) return (
    <>
      {de.error && !avisado && (
        <div role="alert" className="aviso-error fila entre"><p><b>No se pudo actualizar.</b> {de.error.message} Lo que ves puede haber cambiado.</p><button type="button" className="boton segundo" onClick={actualizarTodo}>Actualizar</button></div>
      )}
      <Avisado value={avisado || !!de.error}>{children(de.datos)}</Avisado>
    </>
  );
  if (de.error) {
    const { estado, message } = de.error;
    if (estado === 401 || estado === 403) return <Mensaje titulo="No tienes permiso para ver esto"><p>Pide acceso a quien administra el proyecto.</p></Mensaje>;
    if (estado === 404) return <Mensaje titulo="No encontramos este elemento"><p>Puede que se haya movido o que el enlace esté incompleto.</p></Mensaje>;
    return (
      <div role="alert">
        <Mensaje titulo="No se pudieron cargar los datos"><p>{message}</p><button type="button" className="boton" onClick={de.reintentar}>Reintentar</button></Mensaje>
      </div>
    );
  }
  return <p className="mensaje suave" role="status">Cargando datos</p>;
}
