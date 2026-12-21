import { useMemo } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router';
import { consulta, useApi, type Agenda as DatosAgenda } from '../api';
import { Descargar } from '../components/Descargar';
import { Entrada } from '../components/formulario';
import { Reparto } from '../components/graficas';
import { Icono } from '../components/Icono';
import { Mapa } from '../components/Mapa';
import { useProyecto } from '../components/Marco';
import { Carga, Mensaje } from '../components/piezas';
import { diaEnPalabras, mesEnPalabras, numero } from '../formato';

const otroMes = (mes: string, n: number) => { const d = new Date(mes + '-01T00:00:00Z'); d.setUTCMonth(d.getUTCMonth() + n); return d.toISOString().slice(0, 7); };

/** Una barra por cada día con visitas. Elegir un día cambia el mapa y la lista. */
function Dias({ a, dia, elegir }: { a: DatosAgenda; dia: string | null; elegir: (d: string | null) => void }) {
  const tope = Math.max(1, ...a.dias.map(d => d.pendientes + d.hechas));
  return (
    <div className="dias-mes">{a.dias.toSorted((x, y) => x.dia.localeCompare(y.dia)).map(d => (
      <button type="button" key={d.dia} aria-pressed={d.dia === dia} onClick={() => elegir(d.dia === dia ? null : d.dia)} aria-label={`${diaEnPalabras(d.dia)}: ${d.pendientes} por hacer, ${d.hechas} realizadas`}>
        <span>{diaEnPalabras(d.dia).slice(0, 3)} {Number(d.dia.slice(8))}</span>
        <Reparto partes={[{ nombre: 'Por hacer', valor: d.pendientes, texto: numero(d.pendientes), tono: 'hecho' }, { nombre: 'Realizadas', valor: d.hechas, texto: numero(d.hechas), tono: 'curso' }]} total={tope} />
        <span>{numero(d.pendientes + d.hechas)}</span>
      </button>
    ))}</div>
  );
}

export function Agenda() {
  const p = useProyecto(), aqui = useLocation();
  const [url, setUrl] = useSearchParams();
  const f = { mes: url.get('mes'), persona: url.get('persona'), lugar: url.get('lugar') }, dia = url.get('dia'), sitios = url.get('sitios');
  const agenda = useApi<DatosAgenda>(`/projects/${p.id}/agenda${consulta(f)}`);
  const poner = (o: Record<string, string | null>) => setUrl(consulta({ ...f, dia, sitios, ...o }), { preventScrollReset: true });
  const ruta = p.modulos.includes('ordenes') ? (o: string) => `${p.ruta}/ordenes/${encodeURIComponent(o)}` : p.modulos.includes('proyectos') ? (o: string) => `${p.ruta}/proyectos${consulta({ orden: o })}` : null;
  return (
    <>
      <div className="fila entre"><h1>Agenda</h1>{agenda.datos?.hay && <Descargar ruta={`/projects/${p.id}/exports/agenda${consulta({ ...f, mes: agenda.datos.mes, dia })}`} />}</div>
      <Carga de={agenda}>
        {a => !a.hay ? <Mensaje titulo="Todavía no hay visitas"><p>Se programan desde una orden, al asignarla a una persona.</p></Mensaje>
          : <Mes a={a} cargando={agenda.cargando} {...{ dia, sitios, poner, ruta, desde: aqui.pathname + aqui.search, persona: f.persona ?? '', lugar: f.lugar ?? '' }} />}
      </Carga>
    </>
  );
}

interface Propios { a: DatosAgenda; cargando: boolean; dia: string | null; sitios: string | null; persona: string; lugar: string; desde: string; poner: (o: Record<string, string | null>) => void; ruta: ((o: string) => string) | null }

function Mes({ a, cargando, dia, sitios, persona, lugar, desde, poner, ruta }: Propios) {
  const { lista, puntos, sinPosicion } = useMemo(() => {
    const ids = sitios ? new Set(sitios.split(',')) : null, delDia = a.items.filter(x => !dia || x.dia === dia);
    const lista = delDia.filter(x => !ids || (x.punto !== null && ids.has(x.punto))), cuenta = new Map<string, [number, number]>();
    for (const x of lista) if (x.punto) { const c = cuenta.get(x.punto) ?? [0, 0]; cuenta.set(x.punto, [c[0] + 1, c[1] + Number(x.pendiente)]); }
    return { lista, sinPosicion: lista.filter(x => !x.punto).length, puntos: a.puntos.filter(x => cuenta.has(x.id)).map(x => ({ ...x, visitas: cuenta.get(x.id)![0], pendientes: cuenta.get(x.id)![1] })) };
  }, [a, dia, sitios]);
  const cambiarMes = (mes: string) => poner({ mes, dia: null, sitios: null });
  const filtros = dia || sitios, suma = a.items.length;
  return (
    <div className={`agenda${cargando ? ' cargando' : ''}`} aria-busy={cargando}>
      <div className="rejilla filtros">
        <Entrada etiqueta="Persona"><select value={persona} onChange={e => poner({ mes: null, persona: e.target.value || null, dia: null, sitios: null })}><option value="">Todas</option>{a.personas.map(x => <option key={x.id} value={x.id}>{x.nombre}</option>)}</select></Entrada>
        {a.lugares.length > 1 && <Entrada etiqueta={a.nivel}><select value={lugar} onChange={e => poner({ mes: null, lugar: e.target.value || null, dia: null, sitios: null })}><option value="">Todos</option>{a.lugares.map(x => <option key={x.id} value={x.id}>{x.nombre}</option>)}</select></Entrada>}
        <Entrada etiqueta="Mes"><select value={a.mes} onChange={e => cambiarMes(e.target.value)}>
          {!a.meses.some(m => m.mes === a.mes) && <option value={a.mes}>{mesEnPalabras(a.mes)}, sin visitas</option>}
          {a.meses.map(m => <option key={m.mes} value={m.mes}>{mesEnPalabras(m.mes)}, {numero(m.visitas)} {m.visitas === 1 ? 'visita' : 'visitas'}</option>)}
        </select></Entrada>
      </div>
      <section className="bloque">
        <div className="fila entre cabeza-mes">
          <button type="button" className="boton segundo" aria-label="Mes anterior" onClick={() => cambiarMes(otroMes(a.mes, -1))}><Icono nombre="atras" /></button>
          <h2>{mesEnPalabras(a.mes)}</h2>
          <button type="button" className="boton segundo" aria-label="Mes siguiente" onClick={() => cambiarMes(otroMes(a.mes, 1))}><Icono nombre="adelante" /></button>
        </div>
        {a.dias.length ? <Dias a={a} dia={dia} elegir={d => poner({ dia: d, sitios: null })} /> : <p className="suave hueco">No hay visitas este mes.</p>}
        <p className="leyenda"><span className="con-pendientes"><i />Por hacer</span><span className="sin-pendientes"><i />Realizadas</span></p>
      </section>
      <section className="bloque">
        <div className="fila entre">
          <h2>{dia ? `Mapa del ${diaEnPalabras(dia).toLowerCase()}` : `Mapa de ${mesEnPalabras(a.mes).toLowerCase()}`}</h2>
          {sitios && <button type="button" className="boton segundo" onClick={() => poner({ sitios: null })}>Ver todos los lugares</button>}
        </div>
        {puntos.length > 0 ? <Mapa puntos={puntos} alElegir={ids => poner({ sitios: ids.join(',') })} /> : <p className="suave hueco">{lista.length ? 'Estos lugares no tienen coordenadas registradas.' : 'No hay visitas que mostrar.'}</p>}
        <p className="suave chico">Las posiciones son de referencia: sirven para ubicarse, no para llegar. No calculan distancias ni rutas por carretera. Elige un círculo o un país para acercarte.</p>
        {sinPosicion > 0 && puntos.length > 0 && <p className="suave chico">{numero(sinPosicion)} visitas están en lugares sin coordenadas y solo salen en la lista.</p>}
      </section>
      <section className="bloque visitas-mes">
        <div className="fila entre">
          <h2 role="status">{dia ? diaEnPalabras(dia) : mesEnPalabras(a.mes)}, {numero(lista.length)} {lista.length === 1 ? 'visita' : 'visitas'}{filtros && lista.length !== suma && <span className="suave"> de {numero(suma)} del mes</span>}</h2>
          {filtros && <button type="button" className="boton segundo" onClick={() => poner({ dia: null, sitios: null })}>Ver todo el mes</button>}
        </div>
        {lista.length === 0 ? <p className="suave hueco">No hay visitas con estos filtros.</p> : (
          <div className="desliza alta">
            <table>
              <thead><tr><th>Fecha</th><th>Horario</th><th>Lugar</th><th>Persona</th><th>Orden</th><th>Estado</th></tr></thead>
              <tbody>{lista.map(x => (
                <tr key={x.id}><td>{diaEnPalabras(x.dia)}</td><td>{x.horario}</td><td>{x.lugar}{x.zona && <span className="suave">, {x.zona}</span>}</td><td>{x.persona}</td><td>{ruta ? <Link to={ruta(x.orden)} state={{ desde }}>{x.orden}</Link> : x.orden}</td><td>{x.estado}</td></tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
