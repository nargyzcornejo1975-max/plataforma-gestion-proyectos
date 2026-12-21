import { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router';
import { consulta, useApi, type Actividad as TActividad, type CodigoAcceso, type Cuenta, type Cuentas as TCuentas } from '../api';
import { Accion, leer, useAccion } from '../components/flujo';
import { Casilla, Entrada } from '../components/formulario';
import { Carga, Mensaje, Paginas } from '../components/piezas';
import { fechaYHora, numero } from '../formato';

/** Cuentas y actividad de toda la organización, no de un proyecto. */
export function Administracion() {
  const [url, setUrl] = useSearchParams(), actividad = url.get('ver') === 'actividad';
  return (
    <>
      <div className="fila entre">
        <h1>Administración</h1>
        <div className="opciones" role="group" aria-label="Vista">
          <button type="button" aria-pressed={!actividad} onClick={() => setUrl({})}>Cuentas</button>
          <button type="button" aria-pressed={actividad} onClick={() => setUrl({ ver: 'actividad' })}>Actividad</button>
        </div>
      </div>
      {actividad ? <Actividad /> : <Cuentas />}
    </>
  );
}

/** El enlace se ve una sola vez: la base guarda solo su huella. */
function Enlace({ de, cerrar }: { de: CodigoAcceso & { nombre: string }; cerrar: () => void }) {
  const caja = useRef<HTMLElement>(null), [copiado, setCopiado] = useState('');
  const enlace = `${location.origin}/clave#${de.codigo}`;
  useEffect(() => caja.current?.focus(), [de.codigo]);
  const copiar = () => navigator.clipboard.writeText(enlace).then(() => setCopiado('Enlace copiado.'), () => setCopiado('No se pudo copiar. Selecciona el texto y cópialo.'));
  return (
    <section className="bloque enlace-acceso" ref={caja} tabIndex={-1} aria-label={`Enlace para ${de.nombre}`}>
      <h2>Enlace para {de.nombre}</h2>
      <p>Entrégalo en persona o por un medio de confianza: con él se elige la contraseña de esta cuenta. Sirve una vez, vence el {fechaYHora(de.vence)} y no se volverá a mostrar.</p>
      <Entrada etiqueta="Enlace"><input readOnly value={enlace} onFocus={e => e.currentTarget.select()} /></Entrada>
      <div className="fila"><button type="button" className="boton" onClick={() => void copiar()}>Copiar enlace</button><button type="button" className="boton segundo" onClick={cerrar}>Ya lo entregué</button><span role="status">{copiado}</span></div>
    </section>
  );
}

/** Rol y, si ese rol no ve todo, los proyectos que sí puede ver. */
function Acceso({ d, rol: inicial, suyos, fijo, errores }: { d: TCuentas; rol: string; suyos: string[]; fijo?: boolean; errores: (n: string) => string | undefined }) {
  const [rol, setRol] = useState(inicial), [marcados, setMarcados] = useState(suyos);
  const limitado = d.roles.find(x => x.nombre === rol)?.todos === false;
  return (
    <>
      <Entrada etiqueta="Rol" error={errores('rol')} nota={fijo ? 'No puedes cambiar tu propio rol.' : rol && !limitado ? 'Este rol ve todos los proyectos.' : undefined}>
        <select name="rol" required value={rol} disabled={fijo} onChange={e => setRol(e.target.value)}><option value="">Elige un rol</option>{d.roles.map(x => <option key={x.nombre}>{x.nombre}</option>)}</select>
      </Entrada>
      {limitado && (
        <fieldset className="proyectos-cuenta">
          <legend>Proyectos que puede ver</legend>
          <div className="casillas">{d.proyectos.map(p => <Casilla key={p.id} marcada={marcados.includes(p.id)} alCambiar={v => setMarcados(m => v ? [...m, p.id] : m.filter(x => x !== p.id))}>{p.nombre}</Casilla>)}</div>
          {marcados.map(x => <input key={x} type="hidden" name="proyectos" value={x} />)}
          {errores('proyectos') ? <p className="error chico">{errores('proyectos')}</p> : marcados.length === 0 && <p className="suave chico">Sin proyectos marcados no verá ninguno.</p>}
        </fieldset>
      )}
    </>
  );
}

const proyectosDe = (f: HTMLFormElement) => new FormData(f).getAll('proyectos').map(String);

function Cuentas() {
  const cuentas = useApi<TCuentas>('/admin/users'), { hacer, mensajes, ocupado, campo } = useAccion(cuentas.refrescar);
  const [enlace, setEnlace] = useState<(CodigoAcceso & { nombre: string }) | null>(null), [vuelta, setVuelta] = useState(0);
  const mostrar = (nombre: string) => (r: CodigoAcceso) => { setEnlace({ ...r, nombre }); setVuelta(n => n + 1); return `Enlace creado para ${nombre}.`; };
  return (
    <>
      {mensajes}
      {/* Si la cuenta ya no tiene código, porque se usó o se desactivó, el enlace no sirve. */}
      {enlace && cuentas.datos?.items.find(x => x.id === enlace.id)?.codigoVence !== null && <Enlace de={enlace} cerrar={() => setEnlace(null)} />}
      <Carga de={cuentas}>
        {d => (
          <>
            <section className="bloque">
              <Accion titulo="Crear una cuenta" alEnviar={f => hacer(f, '/admin/users', { correo: leer(f, 'correo'), nombre: leer(f, 'nombre'), rol: leer(f, 'rol'), proyectos: proyectosDe(f) }, mostrar(leer(f, 'nombre')))}>
                <div className="rejilla">
                  <Entrada etiqueta="Nombre" error={campo('nombre')}><input name="nombre" required minLength={2} maxLength={160} autoComplete="off" /></Entrada>
                  <Entrada etiqueta="Correo" error={campo('correo')}><input name="correo" type="email" required maxLength={254} autoComplete="off" /></Entrada>
                  <Acceso key={vuelta} d={d} rol="" suyos={[]} errores={campo} />
                </div>
                <button type="submit" className="boton" disabled={ocupado}>Crear cuenta</button>
              </Accion>
            </section>
            <section className="bloque">
              <h2>{numero(d.items.length)} {d.items.length === 1 ? 'cuenta' : 'cuentas'}</h2>
              <ul className="cuentas">
                {d.items.map(x => <FilaCuenta key={[x.id, x.rol, x.activa, x.proyectos].join()} x={x} d={d} ocupado={ocupado} hacer={hacer} mostrar={mostrar} />)}
              </ul>
            </section>
          </>
        )}
      </Carga>
    </>
  );
}

function FilaCuenta({ x, d, ocupado, hacer, mostrar }: { x: Cuenta; d: TCuentas; ocupado: boolean; hacer: ReturnType<typeof useAccion>['hacer']; mostrar: (n: string) => (r: CodigoAcceso) => string }) {
  const ruta = `/admin/users/${x.id}`, todos = d.roles.find(r => r.nombre === x.rol)?.todos;
  const nombres = d.proyectos.filter(p => x.proyectos.includes(p.id)).map(p => p.nombre).join(', ');
  return (
    <li>
      <div>
        <p><b>{x.nombre}</b>{x.propia && ' (tú)'}{!x.activa && <span className="suave">, desactivada</span>}</p>
        <p className="suave chico">{x.correo}</p>
        <p className="chico">{x.rol}. {todos ? 'Ve todos los proyectos.' : nombres ? `Ve: ${nombres}.` : 'No ve ningún proyecto.'}</p>
        <p className="suave chico">{x.ultimoAcceso ? `Último acceso: ${fechaYHora(x.ultimoAcceso)}.` : 'Nunca ha entrado.'}{x.codigoVence && ` Tiene un enlace sin usar hasta el ${fechaYHora(x.codigoVence)}.`}</p>
      </div>
      <Accion titulo="Cambiar" alEnviar={(f, e) => {
        const que = ((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value;
        if (que === 'enlace') hacer(f, ruta + '/code', undefined, mostrar(x.nombre));
        else hacer(f, ruta, { rol: x.propia ? x.rol : leer(f, 'rol'), activa: que === 'estado' ? !x.activa : x.activa, proyectos: proyectosDe(f) },
          que === 'estado' ? `La cuenta de ${x.nombre} quedó ${x.activa ? 'desactivada' : 'activa'}.` : `Acceso de ${x.nombre} actualizado.`, 'PUT');
      }}>
        <Acceso d={d} rol={x.rol} suyos={x.proyectos} fijo={x.propia} errores={() => undefined} />
        <div className="fila">
          {!x.propia && <button type="submit" value="acceso" className="boton" disabled={ocupado}>Guardar acceso</button>}
          {x.activa && <button type="submit" value="enlace" className="boton segundo" disabled={ocupado}>Crear enlace de contraseña</button>}
          {!x.propia && <button type="submit" value="estado" className="boton segundo" disabled={ocupado}>{x.activa ? 'Desactivar cuenta' : 'Activar cuenta'}</button>}
        </div>
        {!x.propia && x.activa && <p className="suave chico">Al desactivarla se cierran sus sesiones. Lo que hizo se conserva.</p>}
      </Accion>
    </li>
  );
}

function Actividad() {
  const [url, setUrl] = useSearchParams(), persona = url.get('persona') ?? '', accion = url.get('accion') ?? '';
  const datos = useApi<TActividad>('/admin/audit' + consulta({ persona, accion, pagina: url.get('pagina') }));
  const ir = (cambio: Record<string, string>) => setUrl(Object.fromEntries(Object.entries({ ver: 'actividad', persona, accion, ...cambio }).filter(([, v]) => v)));
  return (
    <Carga de={datos}>
      {d => (
        <section className="bloque">
          <div className="rejilla filtros-actividad">
            <Entrada etiqueta="Persona"><select value={persona} onChange={e => ir({ persona: e.target.value })}><option value="">Todas</option>{d.personas.map(x => <option key={x.id} value={x.id}>{x.nombre}</option>)}</select></Entrada>
            <Entrada etiqueta="Acción"><select value={accion} onChange={e => ir({ accion: e.target.value })}><option value="">Todas</option>{d.acciones.map(x => <option key={x.id} value={x.id}>{x.nombre}</option>)}</select></Entrada>
          </div>
          {d.items.length === 0 ? <Mensaje titulo="Sin actividad con estos filtros"><button type="button" className="boton segundo" onClick={() => setUrl({ ver: 'actividad' })}>Quitar filtros</button></Mensaje> : (
            <>
              <p className="suave chico">{numero(d.total)} {d.total === 1 ? 'registro' : 'registros'}, del más reciente al más antiguo. No se pueden editar ni borrar desde la plataforma.</p>
              <ul className="cuentas">
                {d.items.map(x => (
                  <li key={x.id}>
                    <p className="fila entre"><b>{x.accion}</b><span className="suave chico">{x.persona}, {fechaYHora(x.fecha)}</span></p>
                    {x.detalle.length > 0 && <p className="chico detalle">{x.detalle.map(y => `${y.etiqueta}: ${y.valor}`).join('. ')}</p>}
                  </li>
                ))}
              </ul>
              <Paginas de={d} ir={n => ir({ pagina: String(n) })} />
            </>
          )}
        </section>
      )}
    </Carga>
  );
}
