import { useApi, type Personal as TPersonal } from '../api';
import { Accion, leer, useAccion } from '../components/flujo';
import { Entrada } from '../components/formulario';
import { useProyecto } from '../components/Marco';
import { Carga } from '../components/piezas';
import { useSesion } from '../components/Sesion';
import { numero } from '../formato';

export function Personal() {
  const p = useProyecto(), { puede } = useSesion(), base = `/projects/${p.id}/people`;
  const gente = useApi<TPersonal>(base), { hacer, mensajes, ocupado, campo } = useAccion(gente.refrescar);
  return (
    <>
      <h1>Personal</h1>
      {mensajes}
      <Carga de={gente}>
        {d => (
          <>
            {puede('people.write') && (
              <section className="bloque">
                <Accion titulo="Registrar a una persona" alEnviar={f => hacer(f, base, { nombre: leer(f, 'nombre'), nivel: leer(f, 'nivel'), horas: leer(f, 'horas'), base: leer(f, 'base') || null }, 'Persona registrada.')}>
                  <div className="rejilla">
                    <Entrada etiqueta="Nombre" error={campo('nombre')}><input name="nombre" required maxLength={120} autoComplete="off" /></Entrada>
                    <Entrada etiqueta="Nivel" nota="Por ejemplo: especialista." error={campo('nivel')}><input name="nivel" required maxLength={40} autoComplete="off" /></Entrada>
                    <Entrada etiqueta="Horas máximas al día" error={campo('horas')}><input name="horas" type="number" required min={0.5} max={24} step={0.5} defaultValue={8} /></Entrada>
                    <Entrada etiqueta="Base" opcional error={campo('base')}><select name="base" defaultValue=""><option value="">Sin base fija</option>{d.bases.map(b => <option key={b.id} value={b.id}>{b.nombre}</option>)}</select></Entrada>
                  </div>
                  <button type="submit" className="boton" disabled={ocupado}>Registrar</button>
                </Accion>
              </section>
            )}
            <section className="bloque">
              {d.items.length === 0 ? <p className="suave">Todavía no hay personas registradas.</p> : (
                <div className="desliza">
                  <table>
                    <thead><tr><th>Nombre</th><th>Nivel</th><th>Base</th><th>Horas al día</th><th>Visitas pendientes</th><th>Competencias</th></tr></thead>
                    <tbody>{d.items.map(x => (
                      <tr key={x.id}>
                        <td>{x.nombre}{!x.activa && ' (inactiva)'}</td><td>{x.nivel}</td><td>{x.base ?? 'Sin base fija'}</td><td>{numero(x.horas)}</td><td>{numero(x.visitas)}</td>
                        <td>{x.competencias.length ? x.competencias.map(c => <div key={c.nombre}>{c.nombre}<span className="suave">{c.vence ? `, ${c.vigente ? 'vence' : 'venció'} el ${c.vence}` : ', sin vencimiento'}</span></div>) : 'Sin registrar'}</td>
                      </tr>
                    ))}</tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}
      </Carga>
    </>
  );
}
