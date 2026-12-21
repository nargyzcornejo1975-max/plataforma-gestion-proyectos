import { useState } from 'react';
import { consulta, useApi, type Candidatos, type Consulta, type RecursosOrden } from '../api';
import { numero } from '../formato';
import { Accion, leer, Motivo, useAccion } from './flujo';
import { Casilla, Entrada } from './formulario';
import { Carga } from './piezas';
import { useProyecto } from './Marco';
import { useSesion } from './Sesion';

type Accionar = ReturnType<typeof useAccion>;

function Asignar({ base, r, accion }: { base: string; r: RecursosOrden; accion: Accionar }) {
  const [h, setH] = useState({ dia: '', inicio: '09:00', fin: '12:00', zona: r.zona ?? Intl.DateTimeFormat().resolvedOptions().timeZone });
  const [persona, setPersona] = useState('');
  const completo = h.dia >= r.desde && h.fin > h.inicio && !!h.inicio && !!h.zona;
  const gente = useApi<Candidatos>(completo ? `${base}/people${consulta(h)}` : null);
  const lista = completo ? gente.datos?.items : undefined, elegida = lista?.find(x => x.id === persona && !x.impide);
  const poner = (k: keyof typeof h) => (e: { target: { value: string } }) => setH(x => ({ ...x, [k]: e.target.value }));
  return (
    <Accion titulo="Asignar a una persona" alEnviar={x => accion.hacer(x, base + '/assignments', { persona, ...h }, (y: { avisos: string[] }) => { setPersona(''); gente.refrescar(); return ['Visita programada.', ...y.avisos].join(' '); })}>
      <div className="rejilla">
        <Entrada etiqueta="Fecha" error={accion.campo('dia')}><input type="date" required min={r.desde} value={h.dia} onChange={poner('dia')} /></Entrada>
        <Entrada etiqueta="Desde" error={accion.campo('inicio')}><input type="time" required value={h.inicio} onChange={poner('inicio')} /></Entrada>
        <Entrada etiqueta="Hasta" error={accion.campo('fin') ?? (h.fin <= h.inicio ? 'Debe ser posterior a la inicial.' : undefined)}><input type="time" required value={h.fin} onChange={poner('fin')} /></Entrada>
        {!r.zona && (
          <Entrada etiqueta="Zona horaria" error={accion.campo('zona')}><select required value={h.zona} onChange={poner('zona')}>{[...new Set([h.zona, ...Intl.supportedValuesOf('timeZone')])].map(z => <option key={z}>{z}</option>)}</select></Entrada>
        )}
      </div>
      {r.zona && <p className="suave chico">Hora local del lugar ({r.zona.split('/').at(-1)!.replaceAll('_', ' ')}).</p>}
      <Entrada etiqueta="Persona" error={accion.campo('persona') ?? gente.error?.message} nota={lista ? `${numero(lista.filter(x => !x.impide).length)} disponibles de ${numero(lista.length)}` : 'Elige primero la fecha y el horario.'}>
        <select required disabled={!lista} value={elegida ? persona : ''} onChange={e => setPersona(e.target.value)}>
          <option value="">Elige una persona</option>
          {lista?.map(x => <option key={x.id} value={x.id} disabled={!!x.impide}>{x.nombre}{x.impide && ` (${x.impide.toLowerCase()})`}</option>)}
        </select>
      </Entrada>
      {!!elegida?.avisos.length && <p className="siguiente"><b>Revisa antes de asignar.</b> {elegida.avisos.join(' ')}</p>}
      <button type="submit" className="boton" disabled={accion.ocupado || !elegida}>Programar visita</button>
    </Accion>
  );
}

function Reservar({ base, r, accion }: { base: string; r: RecursosOrden; accion: Accionar }) {
  const [id, setId] = useState(r.materiales[0]!.id), [apartada, setApartada] = useState<boolean>();
  const m = r.materiales.find(x => x.id === id) ?? r.materiales[0]!;
  // Si el origen ya apartó unidades, lo normal es que una de ellas sea para esta orden.
  const tomar = m.sinOrden > 0 && (apartada ?? true), tope = tomar ? m.sinOrden : m.disponible;
  return (
    <Accion titulo="Reservar material" alEnviar={x => accion.hacer(x, base + '/reservations', { material: m.id, cantidad: Number(leer(x, 'cantidad')), ya_apartada: tomar }, 'Material reservado para esta orden.')}>
      <Entrada etiqueta="Material" nota={`${numero(m.disponible)} disponibles en ${m.lugar}`} error={accion.campo('material')}>
        <select value={m.id} onChange={e => { setId(e.target.value); setApartada(undefined); }}>{r.materiales.map(x => <option key={x.id} value={x.id}>{x.nombre}, {x.lugar}{x.sugerido && ' (el de este modelo)'}</option>)}</select>
      </Entrada>
      {m.sinOrden > 0 && <Casilla marcada={tomar} alCambiar={setApartada}>Usar de las {numero(m.sinOrden)} ya apartadas que no indican orden</Casilla>}
      <Entrada etiqueta="Cantidad"><input key={m.id} name="cantidad" type="number" required min={1} max={Math.max(tope, 1)} defaultValue={1} /></Entrada>
      {tope === 0 && <p className="suave chico">No queda ninguna unidad disponible.</p>}
      <button type="submit" className="boton" disabled={accion.ocupado || tope === 0}>Reservar</button>
    </Accion>
  );
}

/** Quién hace la orden, cuándo y con qué material. Con `solo` muestra una de las dos partes y no permite cancelar la orden. */
export function Recursos({ proyecto, orden, recursos, alCambiar, solo }: { proyecto: string; orden: string; recursos: Consulta<RecursosOrden>; alCambiar: () => void; solo?: 'personal' | 'inventario' }) {
  const conActivos = useProyecto().modulos.includes('activos');
  const { puede } = useSesion(), base = `/projects/${proyecto}/orders/${encodeURIComponent(orden)}`;
  const visita = useAccion(alCambiar), material = useAccion(alCambiar), cierre = useAccion(alCambiar);
  if (recursos.cargando) return <p className="suave" role="status">Cargando datos</p>;  // Lo que hay todavía es de otra orden.
  return (
    <Carga de={recursos}>
      {r => (
        <>
          {r.usa.personal && solo !== 'inventario' && (
            <section className="historial" id="visitas" tabIndex={-1}>
              <h2>Personal y visitas</h2>
              {visita.mensajes}
              {r.visitas.length === 0 && <p className="suave">Nadie está asignado todavía.</p>}
              {r.visitas.map(x => (
                <div key={x.id} className="recurso">
                  <p className="fila entre"><b>{x.nombre}</b><span className="suave">{x.estado}</span></p>
                  <p className="suave">{x.fecha}, {x.horario}{x.motivo && `. ${x.motivo}`}</p>
                  {x.pendiente && !r.cerrada && puede('orders.write') && (
                    <form className="mover" onSubmit={e => { e.preventDefault(); visita.hacer(e.currentTarget, `${base}/assignments/${encodeURIComponent(x.id)}/done`, undefined, 'Visita marcada como realizada.'); }}>
                      <button type="submit" className="boton segundo" disabled={visita.ocupado}>Marcar como realizada</button>
                    </form>
                  )}
                  {x.pendiente && !r.cerrada && puede('schedule.write') && (
                    <Accion titulo="Cancelar esta visita" alEnviar={f => visita.hacer(f, `${base}/assignments/${encodeURIComponent(x.id)}/cancel`, { motivo: leer(f, 'motivo') }, 'Visita cancelada. El horario quedó libre.')}>
                      <Motivo /><button type="submit" className="boton segundo" disabled={visita.ocupado}>Cancelar visita</button>
                    </Accion>
                  )}
                </div>
              ))}
              {!r.cerrada && puede('schedule.write') && <Asignar base={base} r={r} accion={visita} />}
            </section>
          )}
          {r.usa.inventario && solo !== 'personal' && (
            <section className="historial">
              <h2>Material</h2>
              {material.mensajes}
              {r.reservas.length === 0 && <p className="suave">Esta orden no tiene material reservado.</p>}
              {r.reservas.map(x => (
                <div key={x.id} className="recurso">
                  <p className="fila entre"><b>{numero(x.cantidad)} de {x.nombre}</b><span className="suave">{x.estado}</span></p>
                  <p className="suave">{x.lugar}{x.motivo && `. ${x.motivo}`}</p>
                  {x.activa && !r.cerrada && puede('stock.reserve') && (
                    <Accion titulo="Liberar este material" alEnviar={f => material.hacer(f, `${base}/reservations/${encodeURIComponent(x.id)}/release`, { motivo: leer(f, 'motivo') }, 'Material liberado. Vuelve a estar disponible.')}>
                      <Motivo /><button type="submit" className="boton segundo" disabled={material.ocupado}>Liberar</button>
                    </Accion>
                  )}
                </div>
              ))}
              {!r.cerrada && puede('stock.reserve') && (r.materiales.length ? <Reservar base={base} r={r} accion={material} /> : <p className="suave chico">No hay existencias registradas para el lugar de este activo.</p>)}
            </section>
          )}
          {!solo && (cierre.hay || !r.cerrada) && puede('schedule.write') && (
            <section className="historial">
              {cierre.mensajes}
              {!r.cerrada && (
                <Accion titulo="Cancelar la orden" alEnviar={f => cierre.hacer(f, base + '/cancel', { motivo: leer(f, 'motivo') }, 'Orden cancelada. Sus visitas pendientes y su material quedaron libres.')}>
                  <p>{conActivos ? 'Se cancelan sus visitas pendientes y se libera su material. No se puede deshacer, pero puedes abrir otra orden para el activo.' : 'Deja de contar en el avance. No se puede deshacer.'}</p>
                  <Motivo /><button type="submit" className="boton segundo" disabled={cierre.ocupado}>Cancelar orden</button>
                </Accion>
              )}
            </section>
          )}
        </>
      )}
    </Carga>
  );
}
