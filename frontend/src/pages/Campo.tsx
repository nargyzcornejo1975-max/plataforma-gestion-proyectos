import { useState } from 'react';
import { Link, useLocation, useParams, useSearchParams } from 'react-router';
import { consulta, useApi, type Activo, type CierreOrden, type Orden, type RecursosOrden, type Tema, type Trabajo } from '../api';
import { Cierre, EquiposAnteriores } from '../components/cierre';
import { PasosActivo, PasosOrden } from '../components/flujo';
import { Entrada } from '../components/formulario';
import { Icono } from '../components/Icono';
import { useMarco, useProyecto } from '../components/Marco';
import { Carga, CrearOrden, Estado, Ficha, Garantia, Mensaje, Pasos } from '../components/piezas';
import { Recursos } from '../components/recursos';
import { useSesion } from '../components/Sesion';
import { diaEnPalabras, numero } from '../formato';

const visitas = (n: number) => n === 0 ? 'sin pendientes' : n === 1 ? '1 pendiente' : `${numero(n)} pendientes`;

/** Qué toca hoy. Los filtros viven en la dirección, así volver de una orden deja la lista como estaba. */
export function ListaCampo() {
  const p = useProyecto(), lugar = useLocation();
  const [url, setUrl] = useSearchParams();
  const conActivos = p.modulos.includes('activos'), q = url.get('q') ?? '', persona = url.get('persona') ?? '';
  const [texto, setTexto] = useState(q);
  const trabajo = useApi<Trabajo>(`/projects/${p.id}/worklist${consulta({ q, persona, dia: url.get('dia') })}`);
  const limpiar = () => { setTexto(''); setUrl(consulta({ persona })); };
  return (
    <div className="campo-vista">
      <div className="fila entre"><h1>Órdenes</h1><CrearOrden p={p} /></div>
      <form className="fila buscar-orden" role="search" onSubmit={e => { e.preventDefault(); setUrl(consulta({ q: texto.trim(), persona })); }}>
        <span className="campo buscador"><Icono nombre="buscar" lado={17} /><input type="search" aria-label={conActivos ? 'Buscar por orden, equipo, serie o lugar' : 'Buscar por orden o título'} placeholder={conActivos ? 'Orden, serie o lugar' : 'Orden o título'} maxLength={120} value={texto} onChange={e => setTexto(e.target.value)} /></span>
        <button type="submit" className="boton">Buscar</button>
      </form>
      <Carga de={trabajo}>
        {t => (
          <div className={`campo-lista${trabajo.cargando ? ' cargando' : ''}`} aria-busy={trabajo.cargando}>
            {q ? (
              <div className="fila entre"><p role="status">{t.total === 1 ? '1 orden abierta' : `${numero(t.total)} órdenes abiertas`} con «{q}»</p><button type="button" className="boton segundo" onClick={limpiar}>Quitar búsqueda</button></div>
            ) : t.personas.length > 0 ? (
              <>
                <div className="rejilla">
                  <Entrada etiqueta="Persona"><select value={persona} onChange={e => setUrl(consulta({ persona: e.target.value }))}><option value="">Todas</option>{t.personas.map(x => <option key={x.id} value={x.id}>{x.nombre}</option>)}</select></Entrada>
                  {t.dia && (
                    <Entrada etiqueta="Día"><select value={t.dia} onChange={e => setUrl(consulta({ persona, dia: e.target.value }))}>
                      {!t.dias.some(d => d.dia === t.dia) && <option value={t.dia}>{diaEnPalabras(t.dia)}, sin visitas</option>}
                      {t.dias.map(d => <option key={d.dia} value={d.dia}>{diaEnPalabras(d.dia)}, {visitas(d.pendientes)}</option>)}
                    </select></Entrada>
                  )}
                </div>
                {t.atrasadas && t.dia !== t.atrasadas.dia && (
                  <p className="aviso-error">{t.atrasadas.cantidad === 1 ? 'Hay 1 visita sin marcar' : `Hay ${numero(t.atrasadas.cantidad)} visitas sin marcar`} de días anteriores. <Link className="enlace" to={consulta({ persona, dia: t.atrasadas.dia })}>Ver la más antigua</Link></p>
                )}
              </>
            ) : t.total > 0 && <p className="suave">{p.modulos.includes('personal') ? 'No hay visitas programadas. Estas son las órdenes abiertas.' : `${numero(t.total)} ${t.total === 1 ? 'orden abierta' : 'órdenes abiertas'}`}</p>}
            {t.items.length === 0 ? (
              q ? <Mensaje titulo="Ninguna orden abierta coincide"><p>Revisa la clave o prueba con {conActivos ? 'la serie del equipo' : 'otra palabra del título'}. Las órdenes cerradas no aparecen aquí.</p></Mensaje>
                : t.personas.length > 0 ? <Mensaje titulo="No hay visitas este día"><p>Elige otro día u otra persona.</p></Mensaje>
                  : <Mensaje titulo="No hay órdenes abiertas"><p>{conActivos ? 'Se abren desde la ficha de un activo.' : 'Crea una para empezar.'}</p></Mensaje>
            ) : (
              <ul>
                {t.items.map((x, i) => (
                  <li key={`${x.id}-${i}`}>
                    <Link className="bloque tarjeta-orden" to={`${p.ruta}/ordenes/${encodeURIComponent(x.id)}`} state={{ desde: lugar.pathname + lugar.search }}>
                      {x.visita && <span className="fila entre"><b>{x.visita.horario}</b><span className="suave">{x.visita.pendiente ? x.visita.persona : `${x.visita.persona}, visita hecha`}</span></span>}
                      <strong>{x.lugar}</strong>
                      {x.zona && <span className="suave">{x.zona}</span>}
                      <span className="fila entre chico"><span>{x.id}{x.prioridad && `, prioridad ${x.prioridad.toLowerCase()}`}</span><Estado de={{ ...x.estado, nombre: x.fase }} /></span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
            {t.total > t.items.length && <p className="suave">Se muestran {t.items.length} de {numero(t.total)}. Busca por clave{conActivos ? ', serie o lugar' : ' o título'} para encontrar las demás.</p>}
          </div>
        )}
      </Carga>
    </div>
  );
}

/** Lleva a la sección donde se cumple un requisito y deja ahí el foco del teclado. */
const irA = (id: string) => { const s = document.getElementById(id); s?.scrollIntoView(); s?.focus({ preventScroll: true }); };

function Verificacion({ c, equipo }: { c: CierreOrden; equipo: string | null }) {
  const hechos = c.lista.filter(x => x.hecho).length;
  const destino = (t: Tema, nombre: string) => t === 'evaluacion'
    ? equipo ? <Link className="enlace" to={equipo}>{nombre}</Link> : nombre
    : <button type="button" className="enlace" onClick={() => irA(t === 'visita' ? 'visitas' : t)}>{nombre}</button>;
  return c.cerrada ? null : (
    <section className="bloque verificacion">
      <div className="fila entre"><h2>Lista de verificación</h2><span className="suave">{hechos} de {c.lista.length}</span></div>
      <ul>
        {c.lista.map(x => (
          <li key={x.nombre} className={x.hecho ? 'listo' : undefined}>
            <span className="marca" aria-hidden="true">{x.hecho && <Icono nombre="listo" lado={15} />}</span>
            {x.hecho ? <span>{x.nombre}<span className="solo-lector">: hecho</span></span> : destino(x.tema, x.nombre)}
          </li>
        ))}
      </ul>
    </section>
  );
}

const VISTAS = ['orden', 'equipo', 'material'] as const;

/** Una orden de principio a fin desde el teléfono. Usa los mismos componentes que la vista de escritorio: las reglas no se repiten. */
export function OrdenCampo() {
  const { orden: clave = '' } = useParams();
  return <UnaOrden key={clave} clave={clave} />;
}

function UnaOrden({ clave }: { clave: string }) {
  const p = useProyecto(), { actualizar } = useMarco(), lugar = useLocation();
  const [url] = useSearchParams(), { puede } = useSesion();
  const base = `/projects/${p.id}`, ruta = `${base}/orders/${encodeURIComponent(clave)}`;
  const orden = useApi<Orden>(ruta), cierre = useApi<CierreOrden>(ruta + '/closing'), recursos = useApi<RecursosOrden>(ruta + '/resources');
  const activo = orden.datos?.activo ?? null;
  const equipo = useApi<Activo>(activo && p.modulos.includes('activos') ? `${base}/assets/${encodeURIComponent(activo)}` : null);
  const alCambiar = () => { orden.refrescar(); cierre.refrescar(); recursos.refrescar(); equipo.refrescar(); actualizar(); };
  const vistas = VISTAS.filter(v => v === 'orden' || (v === 'equipo' ? !!activo && p.modulos.includes('activos') : p.modulos.includes('inventario')));
  const vista = vistas.find(v => v === url.get('ver')) ?? 'orden';
  const aqui = `${p.ruta}/ordenes/${encodeURIComponent(clave)}`, desde = (lugar.state as { desde?: string } | null)?.desde ?? p.ruta + '/ordenes';
  const proxima = recursos.datos?.visitas.find(v => v.pendiente);
  const pestana = (a: string, texto: string, icono: 'agenda' | 'ordenes' | 'activos' | 'inventario', actual: boolean) => (
    <Link to={a} state={lugar.state} replace={a !== desde} aria-current={actual ? 'page' : undefined}><Icono nombre={icono} lado={20} />{texto}</Link>
  );
  return (
    <div className="campo-vista campo-orden">
      <Carga de={orden}>
        {o => (
          <>
            <header className="bloque oscuro cabecera-orden">
              <p className="suave">{proxima ? `${proxima.fecha}, ${proxima.horario}` : recursos.datos?.usa.personal ? 'Sin visita pendiente' : p.nombre}</p>
              <h1>{o.lugar}</h1>
              <p className="suave">Orden {o.id}{o.prioridad && `, prioridad ${o.prioridad.toLowerCase()}`}</p>
              <Estado de={o.estado} />
            </header>
            <nav className="pie-campo" aria-label="Orden">
              {p.modulos.includes('personal') ? pestana(desde, 'Agenda', 'agenda', false) : pestana(desde, 'Lista', 'ordenes', false)}
              {pestana(aqui, 'Orden', 'ordenes', vista === 'orden')}
              {vistas.includes('equipo') && pestana(aqui + '?ver=equipo', 'Equipo', 'activos', vista === 'equipo')}
              {vistas.includes('material') && pestana(aqui + '?ver=material', 'Material', 'inventario', vista === 'material')}
            </nav>
            {vista === 'orden' && (
              <>
                <section className="bloque"><Pasos fases={o.fases} /></section>
                {cierre.datos && <Verificacion c={cierre.datos} equipo={vistas.includes('equipo') ? aqui + '?ver=equipo' : null} />}
                <PasosOrden key={`${o.estado.nombre === 'Cancelada'}-${o.fases.pasos.every(x => x.estado === 'hecho')}`} proyecto={p.id} orden={o.id} alCambiar={alCambiar} />
                <Recursos solo="personal" recursos={recursos} proyecto={p.id} orden={o.id} alCambiar={alCambiar} />
                <Cierre proyecto={p.id} orden={o.id} cierre={cierre} alCambiar={alCambiar} />
                <details className="accion"><summary>Datos de la orden</summary><div className="dentro"><Ficha campos={o.campos} />{!o.activo && cierre.datos && !cierre.datos.cerrada && puede('orders.write') && <Link className="boton segundo" to={aqui + '/editar'}>Editar</Link>}</div></details>
              </>
            )}
            {vista === 'equipo' && (
              <Carga de={equipo}>
                {a => (
                  <>
                    <section className="bloque ficha-equipo"><div><p className="suave">{a.tipo}</p><h2>{a.id}</h2></div><Ficha campos={a.campos} /></section>
                    <section className="historial"><h2>Garantía</h2><Garantia de={a.garantia} /></section>
                    <EquiposAnteriores proyecto={p.id} activo={a.id} />
                    <PasosActivo key={a.id} proyecto={p.id} activo={a.id} sinOrden={false} alCambiar={alCambiar} />
                  </>
                )}
              </Carga>
            )}
            {vista === 'material' && <Recursos solo="inventario" recursos={recursos} proyecto={p.id} orden={o.id} alCambiar={alCambiar} />}
          </>
        )}
      </Carga>
    </div>
  );
}
