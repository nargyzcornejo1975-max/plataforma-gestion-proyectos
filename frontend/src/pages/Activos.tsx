import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { Link, useSearchParams } from 'react-router';
import { consulta, useApi, type Activo, type Exploracion, type ListaActivos } from '../api';
import { Icono } from '../components/Icono';
import { useProyecto } from '../components/Marco';
import { EquiposAnteriores } from '../components/cierre';
import { Descargar } from '../components/Descargar';
import { PasosActivo } from '../components/flujo';
import { Carga, Estado, Ficha, Garantia, Mensaje, Pasos } from '../components/piezas';
import { useSesion } from '../components/Sesion';
import { numero } from '../formato';

const COLUMNAS = [['clave', 'Clave'], ['serie', 'Serie'], ['modelo', 'Modelo'], ['lugar', 'Ubicación'], ['estado', 'Estado']] as const;

export function Activos() {
  const p = useProyecto(), base = `/projects/${p.id}`, puedeEditar = useSesion().puede('assets.write') && p.modulos.includes('activos');
  const [params, setParams] = useSearchParams();
  const nodo = params.get('nodo'), estado = params.get('estado'), q = params.get('q') ?? '', enLista = params.get('vista') === 'lista';
  const orden = params.get('orden') ?? 'clave', desc = params.get('desc');
  const [texto, setTexto] = useState(q);
  useEffect(() => setTexto(q), [q]);
  const cambiar = (o: Record<string, string | number | null>) => setParams(consulta({ ...(enLista ? { vista: 'lista', orden, desc } : { nodo }), estado, q, ...o }));

  const lugares = useApi<Exploracion>(enLista ? null : `${base}/locations${consulta({ nodo, estado, q })}`);
  const lista = useApi<ListaActivos>(enLista ? `${base}/assets${consulta({ estado, q, orden, desc, pagina: params.get('pagina') })}` : null);
  const vista = enLista ? lista.datos : lugares.datos;
  const id = enLista ? null : lugares.datos?.activo ?? null;
  const activo = useApi<Activo>(id ? `${base}/assets/${encodeURIComponent(id)}` : null);

  // Al abrir un enlace directo, cada lista se desplaza hasta su elemento elegido sin mover la página.
  const columnas = useRef<HTMLDivElement>(null);
  useEffect(() => {
    for (const lista of columnas.current?.querySelectorAll<HTMLElement>('.lista') ?? []) {
      const x = lista.querySelector('.elegido')?.getBoundingClientRect(), caja = lista.getBoundingClientRect();
      if (x && (x.top < caja.top || x.bottom > caja.bottom)) lista.scrollTop += x.top - caja.top - caja.height / 2;
    }
  }, [lugares.datos]);

  const vacio = estado || q ? (
    <Mensaje titulo="Ningún activo coincide">
      <p>Prueba con otro texto o quita los filtros.</p>
      <button type="button" className="boton" onClick={() => setParams(enLista ? { vista: 'lista' } : {})}>Quitar filtros</button>
    </Mensaje>
  ) : <Mensaje titulo="Todavía no hay activos"><p>{puedeEditar ? 'Registra el primero para ver aquí su ubicación y su avance.' : 'Aparecerán aquí cuando alguien los registre.'}</p></Mensaje>;

  return (
    <>
      <div className="fila entre">
        <h1>{vista ? `${numero(vista.total)} ${vista.total === 1 ? 'activo' : 'activos'}` : 'Activos'}</h1>
        <div className="fila" style={{ flex: '0 1 960px' }}>
          <form className="campo buscador" role="search" onSubmit={e => { e.preventDefault(); cambiar({ q: texto.trim(), nodo: null }); }}>
            <Icono nombre="buscar" lado={17} />
            <input type="search" aria-label="Buscar por ID, serie, sitio u orden" placeholder="ID, serie, sitio u orden" value={texto}
              onChange={e => { setTexto(e.target.value); if (!e.target.value && q) cambiar({ q: null }); }} />
          </form>
          <label className="campo">
            <span className="solo-lector">Estado</span>
            <select value={estado ?? ''} onChange={e => cambiar({ estado: e.target.value || null })}>
              <option value="">Todos los estados</option>
              {vista?.estados.map(e => <option key={e}>{e}</option>)}
            </select>
          </label>
          <div className="opciones" role="group" aria-label="Forma de ver los activos">
            <button type="button" aria-pressed={!enLista} onClick={() => setParams(consulta({ estado, q }))}>Columnas</button>
            <button type="button" aria-pressed={enLista} onClick={() => setParams(consulta({ vista: 'lista', estado, q }))}>Lista</button>
          </div>
          {!!vista?.total && <Descargar ruta={`${base}/exports/assets${consulta({ estado, q, ...(enLista ? { orden, desc } : {}) })}`} />}
          {puedeEditar && <Link className="boton" to={p.ruta + '/activos/nuevo'}><Icono nombre="mas" />Registrar activo</Link>}
        </div>
      </div>
      {enLista ? (
        <Carga de={lista}>
          {l => l.total === 0 ? vacio : (
            <section className={`bloque${lista.cargando ? ' cargando' : ''}`}>
              <div className="desliza">
                <table>
                  <thead><tr>{COLUMNAS.map(([k, n]) => {
                    const sentido = orden !== k ? undefined : desc ? 'descending' : 'ascending';
                    return <th key={k} aria-sort={sentido}><button type="button" onClick={() => cambiar({ orden: k, desc: sentido === 'ascending' ? 'true' : null })}>{n}{sentido && <Icono nombre={desc ? 'abajo' : 'arriba'} lado={14} />}</button></th>;
                  })}<th>Fecha objetivo</th></tr></thead>
                  <tbody>{l.items.map(x => (
                    <tr key={x.id}><td><Link to={consulta({ nodo: x.id })}>{x.id}</Link></td><td>{x.serie}</td><td>{x.modelo}</td><td>{x.lugar}</td><td><Estado de={x.estado} /></td><td>{x.objetivo}</td></tr>
                  ))}</tbody>
                </table>
              </div>
              {l.paginas > 1 && (
                <div className="paginas">
                  <button type="button" className="boton segundo" disabled={l.pagina <= 1} onClick={() => cambiar({ pagina: l.pagina - 1 })}>Anterior</button>
                  <span className="chico">Página {l.pagina} de {l.paginas}</span>
                  <button type="button" className="boton segundo" disabled={l.pagina >= l.paginas} onClick={() => cambiar({ pagina: l.pagina + 1 })}>Siguiente</button>
                </div>
              )}
            </section>
          )}
        </Carga>
      ) : <Carga de={lugares}>
        {l => l.total === 0 ? vacio : (
          <>
            <p className="suave">{l.ruta.map((r, i) => i < l.ruta.length - 1 ? <span key={r.id}>{r.nombre} / </span> : <b key={r.id} style={{ color: 'var(--tinta)' }}>{r.nombre}</b>)}</p>
            <div ref={columnas} className={`columnas activos${lugares.cargando ? ' cargando' : ''}`} style={{ '--niveles': l.columnas.length } as CSSProperties}>
              {l.columnas.map(c => (
                <section key={c.nombre}>
                  <h2>{c.nombre}</h2>
                  <div className="lista">
                    {c.items.map(x => (
                      <button type="button" key={x.id} className={`item${x.seleccionado ? ' elegido' : ''}${x.estado ? ' con-estado' : ''}`} aria-pressed={x.seleccionado} onClick={() => cambiar({ nodo: x.id })}>
                        <span>{x.nombre}</span><span className={x.estado ? 'chico' : undefined}>{x.estado ? x.estado.nombre : numero(x.cantidad)}</span>
                      </button>
                    ))}
                  </div>
                </section>
              ))}
              <section className="detalle">
                <Carga de={activo}>
                  {a => (
                    <>
                      <div className="fila entre" style={{ alignItems: 'start' }}>
                        <div><p className="suave">{a.tipo}</p><h1>{a.id}</h1><Estado de={a.estado} /></div>
                        {puedeEditar && <Link className="boton segundo" to={`${p.ruta}/activos/${encodeURIComponent(a.id)}/editar`}><Icono nombre="editar" />Editar</Link>}
                      </div>
                      <Pasos fases={a.fases} />
                      <Ficha campos={a.campos} />
                      <div className="historial">
                        <h2>Garantía</h2>
                        <Garantia de={a.garantia} />
                      </div>
                      <EquiposAnteriores proyecto={p.id} activo={a.id} />
                      <PasosActivo key={a.id} proyecto={p.id} activo={a.id} sinOrden={!a.orden && (p.modulos.includes('proyectos') || p.modulos.includes('ordenes'))} alCambiar={() => { activo.refrescar(); lugares.refrescar(); }} />
                      <div className="siguiente"><b>{a.orden ? `Orden ${a.orden}` : 'Sin orden de trabajo'}</b><p>Fecha objetivo: {a.objetivo}</p></div>
                      {a.orden && (p.modulos.includes('proyectos') || p.modulos.includes('ordenes')) && <Link className="boton" to={p.ruta + (p.modulos.includes('proyectos') ? '/proyectos' + consulta({ orden: a.orden }) : '/ordenes/' + encodeURIComponent(a.orden))}>Ver orden</Link>}
                    </>
                  )}
                </Carga>
              </section>
            </div>
          </>
        )}
      </Carga>}
    </>
  );
}
