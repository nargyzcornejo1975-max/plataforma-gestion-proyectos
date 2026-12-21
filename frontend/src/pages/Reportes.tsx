import { Link, useSearchParams } from 'react-router';
import { consulta, useApi, type FilaPanel, type Informe } from '../api';
import { Descargar } from '../components/Descargar';
import { Columnas, Franja, Leyenda, type Parte } from '../components/graficas';
import { useProyecto } from '../components/Marco';
import { Carga, Mensaje } from '../components/piezas';
import { millones, numero, porcentaje } from '../formato';

/** Un tema del panel: qué se reparte en cada columna y a dónde lleva para verlo con detalle. */
interface Tema { id: string; nombre: string; titulo: string; valor: string; partes: (f: FilaPanel) => Parte[]; total: (n: number) => string; enlace?: { texto: string; ruta: (f: FilaPanel) => string } }

function temas(r: Informe, usa: (m: string) => boolean): Tema[] {
  const t = r.total, suma = (f: (x: FilaPanel) => number) => r.filas.reduce((a, x) => a + f(x), 0), lista: Tema[] = [];
  const conActivos = usa('activos'), visitas = (f: FilaPanel) => (f.visitas ?? []).reduce((a, x) => a + x.cantidad, 0);
  lista.push({
    id: 'avance', nombre: conActivos ? 'Avance físico' : 'Terminado', titulo: conActivos ? 'Estado de los activos' : 'Estado de las órdenes', valor: porcentaje(t.avanceFisico, 1), total: numero,
    partes: f => f.estados.toSorted((a, b) => ORDEN.indexOf(a.tono) - ORDEN.indexOf(b.tono)).map(e => ({ nombre: e.nombre, valor: e.cantidad, texto: numero(e.cantidad), tono: e.tono })),
    ...(conActivos && { enlace: { texto: 'Ver sus activos', ruta: f => '/activos' + consulta({ nodo: f.id }) } }),
  });
  if (r.costos) lista.push({
    id: 'dinero', nombre: 'Presupuesto usado', titulo: 'Presupuesto usado y disponible', valor: porcentaje(t.uso, 1), total: millones,
    partes: f => {
      const libre = (f.asignado ?? 0) - (f.usado ?? 0);
      return [{ nombre: 'Usado', valor: f.usado ?? 0, texto: numero(f.usado ?? 0), tono: 'hecho' }, { nombre: libre < 0 ? 'Excedido, ya incluido en lo usado' : 'Disponible', valor: libre, texto: numero(Math.abs(libre)), tono: 'pendiente' }];
    },
    enlace: { texto: 'Ver sus costos', ruta: f => '/costos' + consulta({ lugar: f.id }) },
  });
  if (r.filas.some(f => f.visitas)) lista.push({
    id: 'visitas', nombre: 'Visitas por hacer', titulo: 'Visitas por hacer', valor: numero(suma(visitas)), total: numero,
    partes: f => [{ nombre: 'Por hacer', valor: visitas(f), texto: numero(visitas(f)), tono: 'hecho' }], enlace: { texto: 'Ver su agenda', ruta: f => '/agenda' + consulta({ lugar: f.id }) },
  });
  if (r.filas.some(f => f.piezas)) lista.push({
    id: 'piezas', nombre: 'Piezas libres', titulo: 'Piezas en bodega', valor: numero(suma(f => f.piezas?.libres ?? 0)), total: numero,
    partes: f => [{ nombre: 'Libres', valor: f.piezas?.libres ?? 0, texto: numero(f.piezas?.libres ?? 0), tono: 'hecho' }, { nombre: 'Apartadas', valor: f.piezas?.apartadas ?? 0, texto: numero(f.piezas?.apartadas ?? 0), tono: 'curso' }],
    enlace: { texto: 'Ver el inventario', ruta: () => '/inventario' },
  });
  return lista;
}
const ORDEN = ['hecho', 'curso', 'alerta', 'pendiente'];

function Panel({ r, base, usa }: { r: Informe; base: string; usa: (m: string) => boolean }) {
  const p = useProyecto(), [url, setUrl] = useSearchParams();
  const lista = temas(r, usa), tema = lista.find(x => x.id === url.get('ver')) ?? lista[0]!, fila = r.filas.find(f => f.id === url.get('lugar')) ?? r.filas[0]!;
  const poner = (o: Record<string, string>) => setUrl(consulta({ ver: tema.id, lugar: fila.id, ...o }), { replace: true, preventScrollReset: true });
  const partes = tema.partes(fila), suma = partes.reduce((a, x) => a + Math.max(0, x.valor), 0);
  return (
    <>
      <Franja nombre="Qué ver en la gráfica" cifras={lista} elegida={tema.id} elegir={ver => poner({ ver })} />
      <div className="dos-partes">
        <section className="bloque informe">
          <h2>{tema.titulo} por {r.nivel.toLowerCase()}</h2>
          <Columnas filas={r.filas.map(f => { const x = tema.partes(f); return { id: f.id, nombre: f.nombre, total: tema.total(x.reduce((a, y) => a + Math.max(0, y.valor), 0)), partes: x }; })} elegida={fila.id} elegir={lugar => poner({ lugar })} />
          {partes.length > 1 && <Leyenda partes={partes} />}
        </section>
        <section className="bloque informe" aria-live="polite">
          <h2>{fila.nombre}</h2>
          <table><tbody>{partes.map(x => <tr key={x.nombre}><th scope="row"><span className={`estado ${x.tono}`}><i />{x.nombre}</span></th><td className="cifra">{x.texto}</td>{partes.length > 1 && <td className="cifra suave">{porcentaje(suma ? Math.max(0, x.valor) / suma : null, 1)}</td>}</tr>)}</tbody></table>
          {tema.id === 'visitas' && !!fila.visitas?.length && <table><tbody>{fila.visitas.map(x => <tr key={x.nombre}><td>{x.nombre}</td><td className="cifra">{numero(x.cantidad)}</td></tr>)}</tbody></table>}
          <p className="suave chico">{porcentaje(fila.avanceFisico, 1)} {usa('activos') ? 'de avance físico' : 'terminado'}{r.costos && fila.uso !== null && ` y ${porcentaje(fila.uso, 1)} del presupuesto usado`}.</p>
          {tema.enlace && fila.id && <Link className="enlace" to={p.ruta + tema.enlace.ruta(fila)}>{tema.enlace.texto}</Link>}
        </section>
      </div>
      <section className="bloque informe">
        <div className="fila entre"><h2>Tabla por {r.nivel.toLowerCase()}</h2><Descargar ruta={base + '/exports/report'} /></div>
        <div className="desliza">
          <table>
            <thead><tr><th>{r.nivel}</th><th className="cifra">Total</th>{r.total.estados.map(e => <th key={e.nombre} className="cifra">{e.nombre}</th>)}<th className="cifra">{usa('activos') ? 'Avance físico' : 'Terminado'}</th><th className="cifra">Avance ponderado</th>{r.costos && <><th className="cifra">Presupuesto</th><th className="cifra">Usado</th><th className="cifra">% usado</th></>}</tr></thead>
            <tbody>{[...r.filas, r.total].map((f, i) => (
              <tr key={f.id || f.nombre} className={i === r.filas.length ? 'suma' : undefined}>
                <th scope="row">{f.nombre}</th><td className="cifra">{numero(f.total)}</td>{f.estados.map(e => <td key={e.nombre} className="cifra">{numero(e.cantidad)}</td>)}
                <td className="cifra">{porcentaje(f.avanceFisico, 1)}</td><td className="cifra">{porcentaje(f.avancePonderado, 1)}</td>
                {r.costos && <><td className="cifra">{numero(f.asignado ?? 0)}</td><td className="cifra">{numero(f.usado ?? 0)}</td><td className="cifra">{porcentaje(f.uso, 1)}</td></>}
              </tr>
            ))}</tbody>
          </table>
        </div>
        <p className="suave chico">{usa('activos') ? 'El avance físico cuenta solo los activos terminados. El ponderado suma también las fases ya cerradas de los que están en marcha.' : '«Terminado» cuenta solo las órdenes cerradas. El ponderado suma también las fases ya cerradas de las que están en marcha.'}{r.costos && ` Importes en ${r.moneda}.`} «No disponible» significa que no hay nada entre qué dividir.</p>
      </section>
    </>
  );
}

export function Reportes() {
  const p = useProyecto(), base = `/projects/${p.id}`;
  const informe = useApi<Informe>(base + '/report');
  const usa = (m: string) => p.modulos.includes(m);
  return (
    <>
      <h1>Reportes</h1>
      <Carga de={informe}>
        {r => r.filas.length ? <Panel {...{ r, base, usa }} /> : <Mensaje titulo="Todavía no hay datos"><p>El avance no está disponible porque el proyecto no tiene {usa('activos') ? 'activos' : 'órdenes'}.</p></Mensaje>}
      </Carga>
      <section className="bloque informe">
        <h2>Descargar datos</h2>
        <p className="suave">Cada archivo lleva todo el proyecto. Para descargar solo una parte, filtra primero en su pantalla y exporta desde ahí.</p>
        <div className="fila">
          {usa('activos') && <Descargar ruta={base + '/exports/assets'} texto="Activos" />}
          {(usa('proyectos') || usa('ordenes')) && <Descargar ruta={base + '/exports/orders'} texto="Órdenes" />}
          {usa('agenda') && <Descargar ruta={base + '/exports/agenda'} texto="Visitas" />}
          {usa('costos') && <Descargar ruta={base + '/exports/costs'} texto="Costos" />}
        </div>
      </section>
    </>
  );
}
