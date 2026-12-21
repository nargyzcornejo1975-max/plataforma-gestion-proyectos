import { useSearchParams } from 'react-router';
import { consulta, useApi, type Riesgo, type Riesgos as TRiesgos } from '../api';
import { Descargar } from '../components/Descargar';
import { Accion, leer, Motivo, useAccion } from '../components/flujo';
import { Entrada } from '../components/formulario';
import { useProyecto } from '../components/Marco';
import { Carga, Estado } from '../components/piezas';
import { useSesion } from '../components/Sesion';
import { numero } from '../formato';

const TONO = { Alto: 'peligro', Medio: 'curso', Bajo: 'pendiente' } as const;

function Campos({ d, de, campo }: { d: TRiesgos; de?: Riesgo; campo: (n: string) => string | undefined }) {
  const opciones = (xs: string[]) => xs.map(x => <option key={x}>{x}</option>);
  return (
    <div className="rejilla">
      <Entrada etiqueta="Qué puede pasar" error={campo('titulo')}><input name="titulo" required minLength={3} maxLength={200} defaultValue={de?.titulo} autoComplete="off" /></Entrada>
      <Entrada etiqueta="Probabilidad" error={campo('probabilidad')}><select name="probabilidad" required defaultValue={de?.probabilidad ?? ''}><option value="">Elige una</option>{opciones(d.probabilidades)}</select></Entrada>
      <Entrada etiqueta="Impacto" error={campo('impacto')}><select name="impacto" required defaultValue={de?.impacto ?? ''}><option value="">Elige uno</option>{opciones(d.impactos)}</select></Entrada>
      <Entrada etiqueta="Qué se hará para evitarlo" error={campo('mitigacion')}><input name="mitigacion" required minLength={3} maxLength={500} defaultValue={de?.mitigacion} autoComplete="off" /></Entrada>
      <Entrada etiqueta="Responsable" error={campo('responsable')}><input name="responsable" required maxLength={120} defaultValue={de?.responsable} autoComplete="off" /></Entrada>
      <Entrada etiqueta="Lugar" opcional error={campo('lugar')}><select name="lugar" defaultValue={de?.lugar ?? ''}><option value="">Todo el proyecto</option>{d.lugares.map(l => <option key={l.id} value={l.id}>{l.nombre}</option>)}</select></Entrada>
    </div>
  );
}
const cuerpo = (f: HTMLFormElement) => ({ titulo: leer(f, 'titulo'), probabilidad: leer(f, 'probabilidad'), impacto: leer(f, 'impacto'), mitigacion: leer(f, 'mitigacion'), responsable: leer(f, 'responsable'), lugar: leer(f, 'lugar') || null });

export function Riesgos() {
  const p = useProyecto(), { puede } = useSesion(), base = `/projects/${p.id}`, edita = puede('risks.write');
  const [url, setUrl] = useSearchParams();
  const filtros = { estado: url.get('estado') ?? 'abiertos', lugar: url.get('lugar') ?? '', probabilidad: url.get('probabilidad') ?? '', impacto: url.get('impacto') ?? '' };
  const datos = useApi<TRiesgos>(base + '/risks' + consulta(filtros));
  const { hacer, mensajes, ocupado, campo } = useAccion(datos.refrescar);
  const ir = (cambio: Record<string, string>) => setUrl(Object.fromEntries(Object.entries({ ...filtros, ...cambio }).filter(([k, v]) => v && !(k === 'estado' && v === 'abiertos'))), { preventScrollReset: true });
  return (
    <>
      <h1>Riesgos</h1>
      {mensajes}
      <Carga de={datos}>
        {d => (
          <>
            <section className="bloque informe">
              <h2>Riesgos abiertos por probabilidad e impacto</h2>
              <div className="desliza"><table className="matriz">
                <thead><tr><th scope="col">Probabilidad</th>{d.impactos.map(i => <th key={i} scope="col">Impacto {i.toLowerCase()}</th>)}</tr></thead>
                <tbody>{[...d.probabilidades].reverse().map(a => (
                  <tr key={a}><th scope="row">{a}</th>{d.matriz.filter(x => x.probabilidad === a).map(x => {
                    const elegida = filtros.probabilidad === a && filtros.impacto === x.impacto;
                    return (
                      <td key={x.impacto}>
                        <button type="button" className={x.cantidad ? TONO[x.nivel] : undefined} disabled={!x.cantidad && !elegida} aria-pressed={elegida} aria-label={`${x.cantidad} con probabilidad ${a.toLowerCase()} e impacto ${x.impacto.toLowerCase()}. Nivel ${x.nivel.toLowerCase()}`}
                          onClick={() => ir(elegida ? { probabilidad: '', impacto: '' } : { estado: 'abiertos', probabilidad: a, impacto: x.impacto })}><b>{x.cantidad}</b><span>{x.nivel}</span></button>
                      </td>
                    );
                  })}</tr>
                ))}</tbody>
              </table></div>
              <p className="suave chico">Elige una casilla para ver solo esos riesgos. El nivel sale de multiplicar probabilidad por impacto, de 1 a 3 cada uno: desde 6 es alto y desde 3, medio.</p>
            </section>
            {edita && (
              <section className="bloque">
                <Accion titulo="Registrar un riesgo" alEnviar={f => hacer(f, base + '/risks', cuerpo(f), 'Riesgo registrado.')}>
                  <Campos d={d} campo={campo} />
                  <button type="submit" className="boton" disabled={ocupado}>Registrar riesgo</button>
                </Accion>
              </section>
            )}
            <section className={`bloque informe${datos.cargando ? ' cargando' : ''}`}>
              <div className="fila entre"><h2>{numero(d.items.length)} {d.items.length === 1 ? 'riesgo' : 'riesgos'}</h2>{d.items.length > 0 && <Descargar ruta={base + '/exports/risks' + consulta(filtros)} />}</div>
              <div className="rejilla">
                <Entrada etiqueta="Estado"><select value={filtros.estado} onChange={e => ir({ estado: e.target.value })}><option value="abiertos">Sin cerrar</option>{d.estados.map(x => <option key={x}>{x}</option>)}<option value="todos">Todos</option></select></Entrada>
                <Entrada etiqueta="Lugar"><select value={filtros.lugar} onChange={e => ir({ lugar: e.target.value })}><option value="">Todos</option>{d.lugares.map(l => <option key={l.id} value={l.id}>{l.nombre}</option>)}</select></Entrada>
              </div>
              {filtros.probabilidad && <p>Probabilidad {filtros.probabilidad.toLowerCase()} e impacto {filtros.impacto.toLowerCase()}. <button type="button" className="enlace" onClick={() => ir({ probabilidad: '', impacto: '' })}>Ver todos los niveles</button></p>}
              {d.items.length === 0 ? <p className="suave">{d.total === 0 ? 'Todavía no hay riesgos registrados.' : 'Ningún riesgo cumple estos filtros.'}</p> : (
                <ul className="renglones">{d.items.map(x => (
                  <li key={x.id} className="recurso">
                    <p className="fila entre"><b>{x.titulo}</b><Estado de={x.nivel ? { nombre: `Nivel ${x.nivel.toLowerCase()}`, tono: TONO[x.nivel] } : { nombre: 'Sin nivel', tono: 'pendiente' }} /></p>
                    <p className="suave chico">{x.id}, {x.nombreLugar ?? 'todo el proyecto'}. Probabilidad {x.probabilidad.toLowerCase()}, impacto {x.impacto.toLowerCase()}.</p>
                    <p>{x.mitigacion}. <span className="suave">Responsable: {x.responsable}.</span></p>
                    <p className="chico"><b>{x.estado}</b>{x.cierre && ` el ${x.cierre.fecha}: ${x.cierre.motivo}`}</p>
                    {edita && (
                      <div className="rejilla">
                        <Accion titulo="Cambiar estado" alEnviar={(f, e) => {
                          const estado = ((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value ?? '';
                          hacer(f, `${base}/risks/${x.id}/status`, { estado, motivo: leer(f, 'motivo') }, `El riesgo quedó en «${estado}».`);
                        }}>
                          <Motivo />
                          <div className="fila">{d.estados.filter(s => s !== x.estado).map(s => <button key={s} type="submit" value={s} className="boton segundo" disabled={ocupado}>{s === 'Cerrado' ? 'Cerrar' : s === 'Abierto' ? (x.estado === 'Cerrado' ? 'Volver a abrir' : 'Dejar abierto') : 'Poner en atención'}</button>)}</div>
                        </Accion>
                        {x.estado !== 'Cerrado' && (
                          <Accion titulo="Editar" alEnviar={f => hacer(f, `${base}/risks/${x.id}`, cuerpo(f), 'Riesgo actualizado.', 'PUT')}>
                            <Campos key={JSON.stringify(x)} d={d} de={x} campo={campo} />
                            <button type="submit" className="boton" disabled={ocupado}>Guardar cambios</button>
                          </Accion>
                        )}
                      </div>
                    )}
                  </li>
                ))}</ul>
              )}
            </section>
          </>
        )}
      </Carga>
    </>
  );
}
