import { Link, useSearchParams } from 'react-router';
import { consulta, useApi, type Costos as TCostos } from '../api';
import { Descargar } from '../components/Descargar';
import { Accion, leer, Motivo, useAccion } from '../components/flujo';
import { ConSugerenciasLibre, Entrada } from '../components/formulario';
import { useProyecto } from '../components/Marco';
import { Franja, Leyenda, Reparto, type Parte } from '../components/graficas';
import { Carga, Paginas } from '../components/piezas';
import { useSesion } from '../components/Sesion';
import { millones, numero, porcentaje } from '../formato';

const Importe = ({ etiqueta, nombre, opcional, nota, error, inicial }: { etiqueta: string; nombre: string; opcional?: boolean; nota?: string; error?: string; inicial?: number }) => (
  <Entrada etiqueta={etiqueta} opcional={opcional} nota={nota} error={error}><input name={nombre} type="number" inputMode="decimal" required={!opcional} min={0} step="0.01" defaultValue={inicial} /></Entrada>
);

/** Reparte el presupuesto en lo ya usado, lo previsto que aún no se usa y lo que nadie ha comprometido. */
const reparto = (asignado: number, previsto: number, usado: number): Parte[] => {
  const falta = Math.max(0, previsto - usado), margen = Math.max(0, asignado - Math.max(previsto, usado)), parte = (nombre: string, valor: number, tono: Parte['tono']) => ({ nombre, valor, texto: numero(valor), tono });
  return [parte('Usado', usado, 'hecho'), parte('Previsto sin usar', falta, 'curso'), ...(asignado ? [parte('Margen', margen, 'pendiente')] : [])];
};

function PorConcepto({ d }: { d: TCostos }) {
  const de = new Map(d.cruce.map(x => [`${x.lugar}|${x.concepto}`, x]));
  return (
    <section className="bloque informe">
      <div className="desliza"><table>
        <thead><tr><th>Concepto</th>{d.lugares.map(l => <th key={l.id} className="cifra">{l.nombre}</th>)}<th className="cifra">Total</th></tr></thead>
        <tbody>
          {d.conceptos.map(c => (
            <tr key={c.nombre}><th scope="row">{c.nombre}</th>{d.lugares.map(l => { const x = de.get(`${l.id}|${c.nombre}`); return <td key={l.id} className="cifra doble">{x ? <>{numero(x.usado)}<small>{x.previsto ? `${porcentaje(x.usado / x.previsto)} de lo previsto` : 'Sin previsto'}</small></> : 'Sin costos'}</td>; })}<td className="cifra doble"><b>{numero(c.usado)}</b><small>{numero(c.cantidad)} {c.cantidad === 1 ? 'registro' : 'registros'}</small></td></tr>
          ))}
          <tr className="suma"><th scope="row">Usado</th>{d.lugares.map(l => <td key={l.id} className="cifra">{numero(l.usado)}</td>)}<td className="cifra">{numero(d.total.usado)}</td></tr>
        </tbody>
      </table></div>
    </section>
  );
}

export function Costos() {
  const p = useProyecto(), { puede } = useSesion(), base = `/projects/${p.id}`;
  const [url, setUrl] = useSearchParams(), filtros = { concepto: url.get('concepto') ?? '', lugar: url.get('lugar') ?? '', orden: url.get('orden') ?? '' }, tabla = url.get('vista') === 'tabla';
  const datos = useApi<TCostos>(base + '/costs' + consulta({ ...filtros, pagina: url.get('pagina') }));
  const { hacer, mensajes, ocupado, campo } = useAccion(datos.refrescar);
  const ir = (cambio: Record<string, string>) => setUrl(Object.fromEntries(Object.entries({ ...filtros, vista: url.get('vista') ?? '', ...cambio }).filter(([, v]) => v)), { preventScrollReset: true });
  const edita = puede('costs.write'), filtra = Object.values(filtros).some(Boolean);
  return (
    <>
      <h1>Costos</h1>
      {mensajes}
      <Carga de={datos}>
        {d => {
          const t = d.total, excedido = t.disponible < 0 && t.asignado > 0, tope = Math.max(t.asignado, t.previsto, t.usado);
          const partes = reparto(t.asignado, t.previsto, t.usado);
          const lugares = (todo: string) => <select name="lugar" defaultValue=""><option value="">{todo}</option>{d.opciones.map(l => <option key={l.id} value={l.id}>{l.nombre}</option>)}</select>;
          return (
            <>
              <Franja nombre="Resumen del dinero" cifras={[
                { id: 'uso', nombre: 'Presupuesto usado', valor: porcentaje(t.uso, 1) }, { id: 'asignado', nombre: 'Presupuesto', valor: numero(t.asignado) }, { id: 'usado', nombre: 'Usado', valor: numero(t.usado) },
                { id: 'queda', nombre: excedido ? 'Excedido' : 'Disponible', valor: t.asignado ? numero(Math.abs(t.disponible)) : 'Sin presupuesto' }, { id: 'previsto', nombre: 'Costo previsto', valor: numero(t.previsto) },
              ]} />
              <section className="bloque informe">
                <h2>En qué está el dinero</h2>
                <Reparto partes={partes} total={tope} alto={34} />
                <Leyenda partes={partes} conValor />
                <p className="suave chico">Importes en {d.moneda}. «Usado» suma solo los importes reales; un costo sin importe real todavía no cuenta como gasto.</p>
              </section>
              {edita && (
                <section className="bloque acciones-dinero">
                  <Accion titulo="Registrar un costo" alEnviar={f => hacer(f, base + '/costs', { concepto: leer(f, 'concepto'), previsto: leer(f, 'previsto'), real: leer(f, 'real') || null, orden: leer(f, 'orden') || null, lugar: leer(f, 'lugar') || null, nota: leer(f, 'nota') || null }, 'Costo registrado.')}>
                    <div className="rejilla">
                      <Entrada etiqueta="Concepto" nota="Elige uno existente o escribe otro." error={campo('concepto')}><ConSugerenciasLibre nombre="concepto" opciones={d.conceptos.map(c => c.nombre)} /></Entrada>
                      <Importe etiqueta="Importe previsto" nombre="previsto" error={campo('previsto')} />
                      <Importe etiqueta="Importe real" nombre="real" opcional nota="Déjalo vacío si aún no se paga." error={campo('real')} />
                      <Entrada etiqueta="Orden" opcional nota="Si la orden tiene un activo, el costo toma su lugar." error={campo('orden')}><input name="orden" maxLength={60} autoComplete="off" /></Entrada>
                      <Entrada etiqueta="Lugar" opcional error={campo('lugar')}>{lugares('Todo el proyecto')}</Entrada>
                      <Entrada etiqueta="Nota" opcional error={campo('nota')}><input name="nota" maxLength={500} autoComplete="off" /></Entrada>
                    </div>
                    <button type="submit" className="boton" disabled={ocupado}>Registrar costo</button>
                  </Accion>
                  <Accion titulo="Fijar el presupuesto" alEnviar={f => hacer(f, base + '/budget', { lugar: leer(f, 'lugar') || null, importe: leer(f, 'importe'), motivo: leer(f, 'motivo') }, 'Presupuesto guardado.', 'PUT')}>
                    <p className="suave">Hay un presupuesto por lugar. El importe que escribas reemplaza al anterior, que queda en la actividad.</p>
                    <div className="rejilla">
                      <Entrada etiqueta="Lugar" error={campo('lugar')}>{lugares('Todo el proyecto')}</Entrada>
                      <Importe etiqueta="Presupuesto" nombre="importe" error={campo('importe')} />
                      <Motivo />
                    </div>
                    <button type="submit" className="boton" disabled={ocupado}>Guardar presupuesto</button>
                  </Accion>
                </section>
              )}
              {d.lugares.length > 0 && (
                <>
                  <div className="fila entre">
                    <h2>{tabla ? 'Por concepto y lugar' : 'Por lugar'}</h2>
                    <div className="opciones" role="group" aria-label="Cómo organizar los costos">
                      <button type="button" aria-pressed={!tabla} onClick={() => ir({ vista: '' })}>Tarjetas por lugar</button>
                      <button type="button" aria-pressed={tabla} onClick={() => ir({ vista: 'tabla' })}>Tabla por concepto</button>
                    </div>
                  </div>
                  {tabla ? <PorConcepto d={d} /> : (
                    <div className="tarjetas">{d.lugares.map(x => {
                      const queda = x.asignado - x.usado, mas = queda < 0 && x.asignado > 0, elegida = !!x.id && x.id === filtros.lugar;
                      const partesLugar = reparto(x.asignado, x.previsto, x.usado);
                      const dentro = (
                        <>
                          <span className="fila entre"><b>{x.nombre}</b><strong>{x.asignado ? porcentaje(x.uso, 1) : 'Sin presupuesto'}</strong></span>
                          <Reparto partes={partesLugar} total={Math.max(x.asignado, x.previsto, x.usado)} />
                          <span className="fila entre chico suave"><span>Usado {millones(x.usado)}</span>{x.asignado > 0 && <span className={mas ? 'error' : undefined}>{mas ? 'Excedido' : 'Quedan'} {millones(Math.abs(queda))}</span>}</span>
                        </>
                      );
                      return x.id ? <button type="button" key={x.id} className="bloque" aria-pressed={elegida} onClick={() => ir({ lugar: elegida ? '' : x.id })}>{dentro}</button> : <div key="todo" className="bloque">{dentro}</div>;
                    })}</div>
                  )}
                  {!tabla && d.lugares.some(x => x.id) && <p className="suave chico">Elige una tarjeta para ver abajo solo sus registros.</p>}
                </>
              )}
              <section className={`bloque informe${datos.cargando ? ' cargando' : ''}`}>
                <div className="fila entre"><h2>Registros</h2>{d.filtrados > 0 && <Descargar ruta={base + '/exports/costs' + consulta(filtros)} />}</div>
                <form className="rejilla" key={filtros.orden} onSubmit={e => { e.preventDefault(); ir({ orden: leer(e.currentTarget, 'buscar') }); }}>
                  <Entrada etiqueta="Concepto"><select value={filtros.concepto} onChange={e => ir({ concepto: e.target.value })}><option value="">Todos</option>{d.conceptos.map(c => <option key={c.nombre}>{c.nombre}</option>)}</select></Entrada>
                  <Entrada etiqueta="Lugar"><select value={filtros.lugar} onChange={e => ir({ lugar: e.target.value })}><option value="">Todos</option>{d.opciones.map(l => <option key={l.id} value={l.id}>{l.nombre}</option>)}</select></Entrada>
                  <Entrada etiqueta="Buscar por orden" nota="Escribe la clave y pulsa Intro."><input name="buscar" type="search" defaultValue={filtros.orden} maxLength={60} autoComplete="off" /></Entrada>
                </form>
                {d.items.length === 0 ? (filtra ? <p>Ningún costo cumple estos filtros. <button type="button" className="enlace" onClick={() => ir({ concepto: '', lugar: '', orden: '' })}>Quitar filtros</button></p> : <p className="suave">Todavía no hay costos registrados.</p>) : (
                  <>
                    <p className="suave chico">{numero(d.filtrados)} {d.filtrados === 1 ? 'registro' : 'registros'}</p>
                    <ul className="renglones">{d.items.map(x => (
                      <li key={x.id} className="recurso">
                        <p className="fila entre"><b>{x.concepto}</b><b>{x.usado === null ? 'Sin importe real' : numero(x.usado)}</b></p>
                        <p className="fila entre suave chico"><span>{x.orden && <><Link className="enlace" to={`${p.ruta}/ordenes/${encodeURIComponent(x.orden)}`}>{x.orden}</Link>, </>}{x.lugar ?? (x.orden ? 'sin lugar' : 'Todo el proyecto')}, {x.fecha}</span><span>Previsto: {numero(x.previsto)}</span></p>
                        {x.nota && <p className="chico">{x.nota}</p>}
                        {x.anulado ? <p className="chico"><b>Anulado, no suma.</b> {x.anulado}</p> : edita && (
                          <Accion titulo={x.usado === null ? 'Registrar importe real o anular' : 'Corregir o anular'} alEnviar={(f, e) => {
                            const ruta = `${base}/costs/${x.id}`, motivo = leer(f, 'motivo');
                            if (((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value === 'anular') hacer(f, ruta + '/void', { motivo }, 'Costo anulado. Ya no suma.');
                            else hacer(f, ruta + '/actual', { real: leer(f, 'real'), motivo }, 'Importe real guardado.', 'PUT');
                          }}>
                            <div className="rejilla"><Importe etiqueta="Importe real" nombre="real" inicial={x.usado ?? undefined} /><Motivo /></div>
                            <div className="fila">
                              <button type="submit" className="boton" disabled={ocupado}>Guardar importe</button>
                              {/* Anular no necesita importe: sin esto, el campo vacío lo impediría. */}
                              <button type="submit" value="anular" className="boton segundo" disabled={ocupado} onClick={e => { const i = e.currentTarget.form!.elements.namedItem('real') as HTMLInputElement; if (!i.value) i.value = '0'; }}>Anular costo</button>
                            </div>
                          </Accion>
                        )}
                      </li>
                    ))}</ul>
                    <Paginas de={d} ir={n => ir({ pagina: String(n) })} />
                  </>
                )}
              </section>
            </>
          );
        }}
      </Carga>
    </>
  );
}
