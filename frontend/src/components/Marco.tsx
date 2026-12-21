import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useMatch, useNavigate, useOutletContext } from 'react-router';
import { useApi, type Proyecto, type Proyectos } from '../api';
import { MODULOS } from '../modulos';
import { Icono } from './Icono';
import { Marca } from './Marca';
import { Carga, Mensaje } from './piezas';
import { useSesion } from './Sesion';

/** `ruta` es el prefijo de las páginas del proyecto. `refrescar` vuelve a pedir la lista tras crear o cambiar algo; `actualizar` hace lo mismo sin quitar lo que se ve. */
interface Contexto { proyecto: (Proyecto & { ruta: string }) | undefined; proyectos: Proyecto[]; refrescar: () => void; actualizar: () => void }
export const useMarco = () => useOutletContext<Contexto>();
export const useProyecto = () => useMarco().proyecto!;
export const rutaDe = (id: string) => `/p/${encodeURIComponent(id)}`;
/** La página de una orden depende de los módulos del proyecto. */
export const rutaOrden = (p: { ruta: string; modulos: string[] }, id: string) => p.modulos.includes('ordenes') ? `${p.ruta}/ordenes/${encodeURIComponent(id)}` : `${p.ruta}/proyectos?orden=${encodeURIComponent(id)}`;
/** Sin activos no hay avance físico: se cuenta el trabajo terminado. */
export const nombreAvance = (p: { modulos: string[] }) => p.modulos.includes('activos') ? 'avance físico' : 'terminado';
const clase = ({ isActive }: { isActive: boolean }) => `mod${isActive ? ' activo' : ''}`;

export function Marco() {
  const proyectos = useApi<Proyectos>('/projects');
  const { sesion, salir, puede } = useSesion();
  const lugar = useLocation(), ir = useNavigate();
  const [abierto, setAbierto] = useState<'menu' | 'mas' | null>(null);
  const pedido = useMatch('/p/:id/*')?.params.id;

  useEffect(() => setAbierto(null), [lugar.pathname]);
  useEffect(() => {
    if (!abierto) return;
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') setAbierto(null); };
    const clic = (e: MouseEvent) => { if (!(e.target as Element).closest('.barra')) setAbierto(null); };
    addEventListener('keydown', tecla);
    addEventListener('click', clic);
    return () => { removeEventListener('keydown', tecla); removeEventListener('click', clic); };
  }, [abierto]);

  // En las páginas generales, la barra conserva el último proyecto visto.
  const ultimo = useRef<string>(undefined);
  useEffect(() => { if (pedido) ultimo.current = pedido; }, [pedido]);
  const items = proyectos.datos?.items ?? [];
  const encontrado = pedido ? items.find(x => x.id === pedido) : items.find(x => x.id === ultimo.current) ?? items[0];
  const p = encontrado && { ...encontrado, ruta: rutaDe(encontrado.id) };

  const visibles = MODULOS.filter(m => p?.modulos.includes(m.id));
  const enlaces = (secundario: boolean) => p && visibles.filter(m => !!m.secundario === secundario).map(m => (
    <NavLink key={m.id} to={p.ruta + m.ruta} className={clase}><Icono nombre={m.icono} />{m.nombre}</NavLink>
  ));
  const enMas = /^\/(plantillas|administracion)/.test(lugar.pathname) || visibles.some(m => m.secundario && p && lugar.pathname.startsWith(p.ruta + m.ruta));
  const alternar = (cual: 'menu' | 'mas') => setAbierto(abierto === cual ? null : cual);

  return (
    <>
      <a className="saltar" href="#contenido">Ir al contenido</a>
      <header className="barra">
        <nav className="barra-in" aria-label="Principal">
          <Link to={p?.ruta ?? '/'} aria-label="Andamio, ir a Inicio"><Marca /></Link>
          <button type="button" className="mod abre-menu" aria-expanded={abierto === 'menu'} onClick={() => alternar('menu')}><Icono nombre="menu" />Menú</button>
          <div className={`modulos${abierto === 'menu' ? ' abierto' : ''}`}>
            <NavLink to={p?.ruta ?? '/'} end className={clase}><Icono nombre="inicio" />Inicio</NavLink>
            {enlaces(false)}
            <div className="mas">
              <button type="button" className={`mod${enMas ? ' activo' : ''}`} aria-expanded={abierto === 'mas'} onClick={() => alternar('mas')}>Más<Icono nombre="abajo" lado={15} /></button>
              {abierto && (
                <div className="mas-lista">
                  {enlaces(true)}
                  {puede('templates.write') && <NavLink to="/plantillas" className={clase}><Icono nombre="plantillas" />Plantillas</NavLink>}
                  {puede('users.manage') && <NavLink to="/administracion" className={clase}><Icono nombre="administracion" />Administración</NavLink>}
                  <button type="button" className="mod" onClick={() => void salir().catch(() => proyectos.reintentar())}><Icono nombre="salir" />Cerrar sesión</button>
                </div>
              )}
            </div>
          </div>
          {p && (items.length > 1 ? (
            <label className="proyecto-actual">
              <span className="solo-lector">Proyecto</span>
              <select value={p.id} onChange={e => ir(rutaDe(e.target.value))}>{items.map(x => <option key={x.id} value={x.id}>{x.nombre}</option>)}</select>
            </label>
          ) : <p className="proyecto-actual">{p.nombre}</p>)}
        </nav>
      </header>
      <main className="marco" id="contenido" tabIndex={-1}>
        <Carga de={proyectos}>
          {() => pedido && !p
            ? <Mensaje titulo="No encontramos este proyecto"><p>Puede que no exista o que no tengas acceso.</p><Link className="boton" to="/">Ir a Inicio</Link></Mensaje>
            : (
              <>
                <Outlet context={{ proyecto: p, proyectos: items, refrescar: proyectos.reintentar, actualizar: proyectos.refrescar } satisfies Contexto} />
                <p className="suave chico">{pedido && p && `${p.origen} Corte: ${p.corte}. `}Sesión de {sesion.usuario}, {sesion.organizacion}.</p>
              </>
            )}
        </Carga>
      </main>
    </>
  );
}
