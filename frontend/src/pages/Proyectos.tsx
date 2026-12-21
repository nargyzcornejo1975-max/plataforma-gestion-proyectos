import { Link, useSearchParams } from 'react-router';
import { consulta, useApi, type CierreOrden, type Fase, type Orden, type Ordenes, type RecursosOrden } from '../api';
import { nombreAvance, rutaDe, useMarco, useProyecto } from '../components/Marco';
import { PasosOrden } from '../components/flujo';
import { Cierre } from '../components/cierre';
import { Descargar } from '../components/Descargar';
import { Recursos } from '../components/recursos';
import { Carga, CrearOrden, CrearProyecto, Estado, Ficha, Pasos, Progreso } from '../components/piezas';
import { useSesion } from '../components/Sesion';
import { numero, porcentaje } from '../formato';
import { MODULOS } from '../modulos';

export function Proyectos() {
  const p = useProyecto(), { proyectos, actualizar } = useMarco(), base = `/projects/${p.id}`;
  const [q, setQ] = useSearchParams(), { puede } = useSesion();
  const pedida = q.get('orden'), faseUrl = q.get('fase');
  const fases = useApi<{ items: Fase[] }>(base + '/phases');
  // Con solo una orden en el enlace, la API indica en qué fase y página está.
  const filtro = faseUrl ? { fase: faseUrl, pagina: q.get('pagina') } : pedida ? { orden: pedida } : { fase: fases.datos?.items.find(f => f.cantidad)?.id };
  const cadena = consulta(filtro), sinOrdenes = !cadena && !!fases.datos;
  const ordenes = useApi<Ordenes>(cadena ? `${base}/orders${cadena}` : null);
  const fase = faseUrl ?? ordenes.datos?.fase ?? null;
  const ordenId = pedida ?? (ordenes.cargando ? null : ordenes.datos?.items[0]?.id ?? null);
  const orden = useApi<Orden>(ordenId ? `${base}/orders/${encodeURIComponent(ordenId)}` : null);
  const cierre = useApi<CierreOrden>(ordenId ? `${base}/orders/${encodeURIComponent(ordenId)}/closing` : null);
  const recursos = useApi<RecursosOrden>(ordenId ? `${base}/orders/${encodeURIComponent(ordenId)}/resources` : null);
  // La orden cambia de fase: el enlace deja de fijar la anterior y la API indica la nueva.
  const alMover = () => { setQ(consulta({ orden: ordenId })); fases.refrescar(); ordenes.refrescar(); orden.refrescar(); cierre.refrescar(); recursos.refrescar(); actualizar(); };
  const ir = (o: Record<string, string | number | null>) => setQ(consulta({ fase, ...o }));

  return (
    <>
      <div className="fila entre"><h1>Proyectos</h1><div className="fila"><CrearOrden p={p} /><CrearProyecto /></div></div>
      <div className="proyectos">
        {proyectos.filter(x => x.id !== p.id).map(x => (
          <Link key={x.id} className="bloque proyecto" to={rutaDe(x.id) + '/proyectos'}>
            <div><p className="suave">{x.sector}</p><h2>{x.nombre}</h2></div>
            <p className="fila entre"><span>{x.avanceFisico === null ? 'Sin avance todavía' : <><b>{porcentaje(x.avanceFisico)}</b> {nombreAvance(x)}</>}</span><span>{numero(x.total)} {x.unidad}</span></p>
          </Link>
        ))}
        <article className="bloque oscuro proyecto elegido">
          <div><p className="suave">{p.sector}</p><h2>{p.nombre}</h2></div>
          <div>
            <Progreso valor={p.avanceFisico} nombre={nombreAvance(p)} />
            <p className="fila entre" style={{ marginTop: 8 }}><span><b>{porcentaje(p.avanceFisico)}</b> {nombreAvance(p)}</span><span>{numero(p.total)} {p.unidad}</span></p>
          </div>
          <p className="lista-modulos suave">{MODULOS.filter(m => p.modulos.includes(m.id)).map(m => <span key={m.id}>{m.nombre}</span>)}</p>
        </article>
      </div>
      <Carga de={fases}>
        {({ items }) => !p.modulos.includes('proyectos') ? null : (
          <div className="columnas ordenes">
            <section>
              {[...new Set(items.map(f => f.flujo))].flatMap(flujo => [
                <h2 key={flujo}>{flujo}</h2>,
                ...items.filter(f => f.flujo === flujo).map(f => (
                  <button type="button" key={f.id} className={`item${f.id === fase ? ' elegido' : ''}`} aria-pressed={f.id === fase} onClick={() => ir({ fase: f.id })}>
                    <span>{f.nombre}</span><span>{numero(f.cantidad)}</span>
                  </button>
                )),
              ])}
            </section>
            <section>
              <h2>Órdenes de {items.find(f => f.id === fase)?.nombre ?? 'la fase'}</h2>
              {sinOrdenes ? <p className="suave" style={{ padding: 10 }}>Este proyecto todavía no tiene órdenes.</p> : <Carga de={ordenes}>
                {o => o.total === 0 ? <p className="suave" style={{ padding: 10 }}>No hay órdenes en esta fase.</p> : (
                  <div className={ordenes.cargando ? 'cargando' : undefined}>
                    {o.items.map(x => (
                      <button type="button" key={x.id} className={`item de-orden${x.id === ordenId ? ' elegido' : ''}`} aria-pressed={x.id === ordenId} onClick={() => ir({ pagina: o.pagina, orden: x.id })}>
                        <span>{x.id}</span><span>{x.lugar}</span>
                      </button>
                    ))}
                    <Descargar ruta={`${base}/exports/orders${consulta({ fase })}`} texto="Exportar esta fase" />
                    {o.paginas > 1 && (
                      <div className="paginas">
                        <button type="button" className="boton segundo" disabled={o.pagina <= 1} onClick={() => ir({ pagina: o.pagina - 1 })}>Anterior</button>
                        <span className="chico">{o.pagina} de {o.paginas}</span>
                        <button type="button" className="boton segundo" disabled={o.pagina >= o.paginas} onClick={() => ir({ pagina: o.pagina + 1 })}>Siguiente</button>
                      </div>
                    )}
                  </div>
                )}
              </Carga>}
            </section>
            <section className="detalle">
              {!ordenId && !ordenes.cargando ? <p className="suave">Elige una fase con órdenes para ver el detalle.</p> : (
                <Carga de={orden}>
                  {o => (
                    <>
                      <div className="fila entre" style={{ alignItems: 'start' }}>
                        <div>
                          <p className="suave">{o.lugar}</p>
                          <h1>{o.id}</h1>
                          <div className="fila"><Estado de={o.estado} /><span>Prioridad {o.prioridad.toLowerCase()}</span></div>
                        </div>
                        {!o.activo && o.estado.nombre !== 'Cancelada' && !cierre.datos?.cerrada && puede('orders.write') && <Link className="boton segundo" to={`${p.ruta}/ordenes/${encodeURIComponent(o.id)}/editar`}>Editar</Link>}
                        {o.activo && p.modulos.includes('activos') && <Link className="boton" to={p.ruta + '/activos' + consulta({ nodo: o.activo })}>Ver activo</Link>}
                      </div>
                      <Pasos fases={o.fases} />
                      <Ficha campos={o.campos} />
                      <PasosOrden key={`${o.id}-${o.estado.nombre === 'Cancelada'}-${o.fases.pasos.every(x => x.estado === 'hecho')}`} proyecto={p.id} orden={o.id} alCambiar={alMover} />
                      <Recursos key={`recursos-${o.id}`} recursos={recursos} proyecto={p.id} orden={o.id} alCambiar={alMover} />
                      <Cierre key={`cierre-${o.id}`} proyecto={p.id} orden={o.id} cierre={cierre} alCambiar={alMover} />
                      <div className="historial">
                        <h2>Historial</h2>
                        {o.historial.length
                          ? o.historial.map((h, i) => (
                            <div key={i} className="hecho-registrado">
                              <p className="fila entre"><span>{h.fase}</span><span className="suave">{i < o.historial.length - 1 && h.estado === 'en curso' ? h.fecha : `${h.estado}, ${h.fecha}`}</span></p>
                              <p className="suave chico">{h.por}{h.motivo && `: ${h.motivo}`}</p>
                            </div>
                          ))
                          : <p className="suave">Sin movimientos registrados.</p>}
                      </div>
                    </>
                  )}
                </Carga>
              )}
            </section>
          </div>
        )}
      </Carga>
    </>
  );
}
