import { useState, type FormEvent, type ReactNode } from 'react';
import { enviar, useApi, type Evaluacion, type FlujoOrden } from '../api';
import { AvisoError, Casilla, Entrada, useEnvio } from './formulario';
import { useProyecto } from './Marco';
import { Carga } from './piezas';
import { useSesion } from './Sesion';

const lista = (xs: string[]) => new Intl.ListFormat('es').format(xs);
export const Motivo = ({ etiqueta = 'Motivo' }: { etiqueta?: string }) => <Entrada etiqueta={etiqueta}><input name="motivo" required minLength={3} maxLength={500} autoComplete="off" /></Entrada>;
export const leer = (f: HTMLFormElement, k: string) => String(new FormData(f).get(k) ?? '').trim();

/** Envía una acción, muestra el error junto a ella y, si sale bien, avisa y actualiza los datos. */
export function useAccion(alCambiar: () => void) {
  const { ocupado, error, intentar, campo } = useEnvio();
  const [aviso, setAviso] = useState('');
  const hacer = (form: HTMLFormElement, ruta: string, cuerpo: unknown, texto: string | ((r: never) => string), metodo: 'POST' | 'PUT' = 'POST') => {
    setAviso('');
    void intentar(async () => {
      const r = await enviar<never>(metodo, ruta, typeof cuerpo === 'function' ? await cuerpo() : cuerpo);
      form.reset();
      setAviso(typeof texto === 'string' ? texto : texto(r));
      alCambiar();
    });
  };
  const mensajes = <><AvisoError error={error} /><p role="status" className={aviso ? 'aviso-bien' : 'solo-lector'}>{aviso}</p></>;
  return { ocupado, hacer, mensajes, campo, hay: !!aviso || !!error };
}

export const Accion = ({ titulo, abierta, children, alEnviar }: { titulo: string; abierta?: boolean; children: ReactNode; alEnviar: (f: HTMLFormElement, e: FormEvent<HTMLFormElement>) => void }) => (
  <details className="accion" open={abierta}>
    <summary>{titulo}</summary>
    <form onSubmit={e => { e.preventDefault(); alEnviar(e.currentTarget, e); }}>{children}</form>
  </details>
);

/** Mover una orden y autorizar la intervención. El servidor decide qué pasos se pueden dar; aquí solo se muestran. */
export function PasosOrden({ proyecto, orden, alCambiar }: { proyecto: string; orden: string; alCambiar: () => void }) {
  const conActivos = useProyecto().modulos.includes('activos');
  const { puede } = useSesion(), base = `/projects/${proyecto}/orders/${encodeURIComponent(orden)}`;
  const flujo = useApi<FlujoOrden>(base + '/flow');
  const { ocupado, hacer, mensajes } = useAccion(() => { flujo.refrescar(); alCambiar(); });
  return (
    <Carga de={flujo}>
      {f => {
        const a = f.autorizacion, u = a.ultima;
        return (
          <>
            {mensajes}
            {!f.cerrada && puede('orders.write') && (
              <section className="historial" id="fase" tabIndex={-1}>
                <h2>Mover de fase</h2>
                {f.salidas.length === 0 ? <p>Esta fase no tiene un paso siguiente.{conActivos && ' La orden avanza cuando se aprueba una evaluación del activo.'}</p> : (
                  <form className="mover" onSubmit={e => {
                    e.preventDefault();
                    const s = f.salidas.find(x => x.id === ((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value);
                    if (s) hacer(e.currentTarget, base + '/moves', { desde: f.fase, hasta: s.id, motivo: leer(e.currentTarget, 'motivo') }, `La orden pasó a ${s.nombre}.`);
                  }}>
                    {f.salidas.some(s => !s.bloqueo) && <Motivo etiqueta="Motivo del cambio" />}
                    {f.salidas.map(s => s.bloqueo
                      ? <p key={s.id} className="siguiente"><b>Todavía no puede pasar a {s.nombre}.</b> {s.bloqueo}</p>
                      : <button key={s.id} type="submit" value={s.id} className={`boton${s.atras ? ' segundo' : ''}`} disabled={ocupado}>{s.atras ? 'Volver a' : 'Pasar a'} {s.nombre}</button>)}
                  </form>
                )}
              </section>
            )}
            {a.fases.length > 0 && !f.cerrada && (
              <section className="historial" id="autorizacion" tabIndex={-1}>
                <h2>Autorización para intervenir</h2>
                <p>{a.concedida && u ? <><b>Autorizada</b> por {u.por} el {u.fecha}. Referencia: {u.referencia}.</> : <><b>Sin autorizar.</b> {u && `${u.por} la retiró el ${u.fecha}: ${u.motivo}. `}Hace falta para entrar en {lista(a.fases)}.{conActivos && ' Una garantía vigente no la sustituye.'}</>}</p>
                {puede('interventions.authorize') && (
                  <Accion key={String(a.concedida)} titulo={a.concedida ? 'Retirar la autorización' : 'Autorizar la intervención'} alEnviar={x => hacer(x, base + '/authorizations',
                    { conceder: !a.concedida, referencia: leer(x, 'referencia'), motivo: leer(x, 'motivo') }, a.concedida ? 'Autorización retirada.' : 'Intervención autorizada.')}>
                    <Entrada etiqueta="Documento o referencia"><input name="referencia" required minLength={3} maxLength={200} autoComplete="off" /></Entrada>
                    <Motivo />
                    <button type="submit" className={`boton${a.concedida ? ' segundo' : ''}`} disabled={ocupado}>{a.concedida ? 'Retirar' : 'Autorizar'}</button>
                  </Accion>
                )}
              </section>
            )}
          </>
        );
      }}
    </Carga>
  );
}

/** Evaluar un activo, responder a su evaluación y abrir su orden. */
export function PasosActivo({ proyecto, activo, sinOrden, alCambiar }: { proyecto: string; activo: string; sinOrden: boolean; alCambiar: () => void }) {
  const { puede } = useSesion(), base = `/projects/${proyecto}/assets/${encodeURIComponent(activo)}`;
  const consulta = useApi<Evaluacion>(base + '/assessment');
  const [inspeccion, setInspeccion] = useState(false);
  const { ocupado, hacer, mensajes } = useAccion(() => { setInspeccion(false); consulta.refrescar(); alCambiar(); });
  return (
    <Carga de={consulta}>
      {v => (
        <section className="historial">
          <h2>Evaluación</h2>
          {mensajes}
          {v.evaluable && (
            <p>
              {v.recomendacion ? <>La regla del modelo recomienda <b>{v.recomendacion}</b>.</> : <><b>No hay recomendación.</b> {v.faltan.join(' ')}</>}
              {v.regla?.ficticia && ' Es una regla ficticia: no sirve para intervenir un equipo real.'}
            </p>
          )}
          {v.evaluable && puede('assessments.write') && (
            <Accion titulo="Evaluar el activo" alEnviar={x => hacer(x, base + '/assessments', { inspeccion, motivo: leer(x, 'motivo'), decision: leer(x, 'decision') || null },
              (r: { decision: string; faltan: string[] }) => r.faltan.length ? `La evaluación quedó pendiente. ${r.faltan.join(' ')}` : `Evaluación registrada: ${r.decision}. Otra persona debe aprobarla.`)}>
              {v.pideInspeccion && <Casilla marcada={inspeccion} alCambiar={setInspeccion}>El equipo se inspeccionó</Casilla>}
              {v.recomendacion && (
                <Entrada etiqueta="Decisión"><select name="decision" defaultValue={v.recomendacion}>{v.decisiones.map(d => <option key={d} value={d}>{d}{d === v.recomendacion && ' (recomendada)'}</option>)}</select></Entrada>
              )}
              <Motivo />
              {v.faltan.length > 0 && <p className="suave chico">Puedes dejar constancia, pero quedará pendiente hasta que se complete lo que falta.</p>}
              <button type="submit" className="boton" disabled={ocupado}>Registrar evaluación</button>
            </Accion>
          )}
          {v.evaluable && !v.regla && puede('templates.write') && (
            <Accion titulo="Definir la regla de este modelo" alEnviar={x => hacer(x, base + '/rule', { decision: leer(x, 'decision'), fuente: leer(x, 'fuente'), inspeccion: new FormData(x).has('inspeccion') }, 'Regla guardada. Vale para todos los activos de este modelo.')}>
              <Entrada etiqueta="Qué recomienda"><select name="decision" required defaultValue=""><option value="">Elige una opción</option>{v.decisiones.map(d => <option key={d}>{d}</option>)}</select></Entrada>
              <Entrada etiqueta="Fuente" nota="Documento o persona que respalda la regla."><input name="fuente" required maxLength={120} autoComplete="off" /></Entrada>
              <label className="casilla"><input type="checkbox" name="inspeccion" defaultChecked /><span>Exige inspeccionar el equipo</span></label>
              <button type="submit" className="boton" disabled={ocupado}>Guardar regla</button>
            </Accion>
          )}
          {v.porDecidir && (v.propia
            ? <p className="siguiente">La evaluación espera aprobación. Como la hiciste tú, debe aprobarla otra persona.</p>
            : !puede('assessments.approve') ? <p className="siguiente">La evaluación espera aprobación.</p> : (
              <form className="mover siguiente" onSubmit={e => {
                e.preventDefault();
                const aprobar = ((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value === 'si';
                hacer(e.currentTarget, `${base}/assessments/${encodeURIComponent(v.porDecidir!)}/approval`, { aprobar, motivo: leer(e.currentTarget, 'motivo') }, aprobar ? 'Evaluación aprobada.' : 'Evaluación rechazada. El activo se puede volver a evaluar.');
              }}>
                <p>Propone <b>{v.evaluaciones[0]?.decision}</b> y espera tu respuesta.</p>
                <Motivo etiqueta="Motivo de la respuesta" />
                <div className="fila">
                  <button type="submit" value="si" className="boton" disabled={ocupado}>Aprobar</button>
                  <button type="submit" value="no" className="boton segundo" disabled={ocupado}>Rechazar</button>
                </div>
              </form>
            ))}
          {v.evaluaciones.map(x => (
            <div key={x.id} className="hecho-registrado">
              <p className="fila entre"><b>{x.decision}</b><span className="suave">{[x.aprobacion, x.fecha].filter(Boolean).join(', ')}</span></p>
              <p className="suave">{[x.motivo, ...x.faltan].join('. ').replaceAll('..', '.')}</p>
              {(x.por || x.decidio) && <p className="suave chico">{[x.por && `Evaluó ${x.por}`, x.decidio && `Respondió ${x.decidio}`].filter(Boolean).join('. ')}{x.respuesta && `: ${x.respuesta}`}</p>}
            </div>
          ))}
          {sinOrden && puede('orders.write') && (
            <Accion titulo="Abrir una orden de trabajo" alEnviar={x => hacer(x, `/projects/${proyecto}/orders`, { activo, motivo: leer(x, 'motivo') }, (r: { id: string }) => `Orden ${r.id} abierta.`)}>
              <Motivo />
              <button type="submit" className="boton" disabled={ocupado}>Abrir orden</button>
            </Accion>
          )}
        </section>
      )}
    </Carga>
  );
}
