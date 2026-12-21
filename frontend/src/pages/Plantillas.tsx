import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { Link, useBlocker, useNavigate, useParams } from 'react-router';
import { enviar, useApi, type CampoPlantilla, type Definicion, type FasePlantilla, type PlantillaResumen, type VersionPlantilla } from '../api';
import { AvisoError, Casilla, claveDe, Entrada, useEnvio } from '../components/formulario';
import { Icono } from '../components/Icono';
import { Carga, Mensaje } from '../components/piezas';
import { useSesion } from '../components/Sesion';
import { numero } from '../formato';
import { MODULOS } from '../modulos';

const enlace = (codigo: string, version: number) => `/plantillas/${encodeURIComponent(codigo)}/${version}`;

export function Plantillas() {
  const lista = useApi<{ items: PlantillaResumen[] }>('/templates');
  const ir = useNavigate(), { ocupado, error, intentar, campo } = useEnvio(), { puede } = useSesion();
  const crear = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const nombre = new FormData(e.currentTarget).get('nombre');
    void intentar(async () => { const r = await enviar<{ codigo: string; version: number }>('POST', '/templates', { nombre }); ir(enlace(r.codigo, r.version)); });
  };
  return (
    <>
      <h1>Plantillas</h1>
      <p className="suave">Una plantilla define los campos, las fases y los módulos de un tipo de proyecto. Cada proyecto conserva la versión con la que se creó.</p>
      <Carga de={lista}>
        {r => r.items.length === 0 ? <Mensaje titulo="Todavía no hay plantillas"><p>Crea la primera con el formulario de abajo.</p></Mensaje> : (
          <ul className="bloque renglones">
            {r.items.map(x => (
              <li key={x.codigo} className="fila entre">
                <div><h2>{x.nombre}</h2><p className="suave chico">{x.proyectos === 1 ? '1 proyecto la usa' : `${numero(x.proyectos)} proyectos la usan`}</p></div>
                <div className="fila">
                  {x.borrador && <Link className="boton" to={enlace(x.codigo, x.borrador)}>Continuar borrador</Link>}
                  {x.versiones.map(v => <Link key={v.version} className="boton segundo" to={enlace(x.codigo, v.version)}>Versión {v.version}</Link>)}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Carga>
      {puede('templates.write') && <form className="bloque formulario" onSubmit={crear}>
        <h2>Crear plantilla</h2>
        <AvisoError error={error} />
        <div className="fila" style={{ alignItems: 'end' }}>
          <Entrada etiqueta="Nombre" error={campo('nombre')}><input name="nombre" required maxLength={120} /></Entrada>
          <button type="submit" className="boton" disabled={ocupado}><Icono nombre="mas" />Crear plantilla</button>
        </div>
      </form>}
    </>
  );
}

export function EditorPlantilla() {
  const { codigo = '', version = '' } = useParams();
  const datos = useApi<VersionPlantilla>(`/templates/${encodeURIComponent(codigo)}/versions/${encodeURIComponent(version)}`);
  // La versión forma parte de la clave para empezar de cero al pasar de una a otra.
  return <Carga de={datos}>{v => v.codigo === codigo && String(v.version) === version ? <Editor key={`${v.codigo}@${v.version}`} v={v} recargar={datos.reintentar} /> : null}</Carga>;
}

const TIPOS: Record<CampoPlantilla['tipo'], string> = { text: 'Texto', integer: 'Número entero', number: 'Número con decimales', money: 'Dinero', date: 'Fecha', boolean: 'Sí o no', choice: 'Lista de opciones' };
const TONOS = { pendiente: 'Pendiente (gris claro)', curso: 'En curso (negro)', alerta: 'Atención (gris)', hecho: 'Hecho (naranja)' };
const GRUPOS = [['project', 'Datos del proyecto'], ['asset', 'Datos del activo'], ['order', 'Datos de la orden']] as const;
const mover = <T,>(xs: T[], i: number, d: number) => { const r = [...xs]; [r[i], r[i + d]] = [r[i + d]!, r[i]!]; return r; };
const poner = <T,>(xs: T[], i: number, o: Partial<T>) => xs.map((x, j) => j === i ? { ...x, ...o } : x);

/** Lista ordenable: cada fila se puede subir, bajar o quitar. */
function Filas<T>({ items, cambiar, nombre, children, agregar, minimo = 0 }: { items: T[]; cambiar: (xs: T[]) => void; nombre: (x: T) => string; children: (x: T, i: number) => ReactNode; agregar?: { texto: string; crear: () => T }; minimo?: number }) {
  return (
    <>
      <ol className="filas">
        {items.map((x, i) => (
          <li key={i}>
            <div className="contenido">{children(x, i)}</div>
            <div className="acciones">
              <button type="button" aria-label={`Subir ${nombre(x)}`} disabled={i === 0} onClick={() => cambiar(mover(items, i, -1))}><Icono nombre="arriba" /></button>
              <button type="button" aria-label={`Bajar ${nombre(x)}`} disabled={i === items.length - 1} onClick={() => cambiar(mover(items, i, 1))}><Icono nombre="abajo" /></button>
              <button type="button" aria-label={`Quitar ${nombre(x)}`} disabled={items.length <= minimo} onClick={() => cambiar(items.filter((_, j) => j !== i))}><Icono nombre="quitar" /></button>
            </div>
          </li>
        ))}
      </ol>
      {agregar && <button type="button" className="boton segundo agregar" onClick={() => cambiar([...items, agregar.crear()])}><Icono nombre="mas" />{agregar.texto}</button>}
    </>
  );
}

const faseNueva = (): FasePlantilla => ({ codigo: 'F' + crypto.randomUUID().slice(0, 8), nombre: '', siguientes: [], requiere_autorizacion: false });
const vuelve = (fases: FasePlantilla[], i: number) => i > 0 && fases[i]!.siguientes.includes(fases[i - 1]!.codigo);

/** Completa lo que la persona no escribe: claves de campos y niveles, y el orden de las fases. */
function preparar(d: Definicion): Definicion {
  const libre = (texto: string, usadas: Set<string>) => {
    const base = claveDe(texto, '_', 36) || 'dato';
    let k = base;
    for (let i = 2; usadas.has(k); i++) k = `${base}_${i}`;
    usadas.add(k);
    return k;
  };
  const deNivel = new Set(d.config.niveles.map(n => n.clave)), niveles = d.config.niveles.map(n => n.clave ? n : { ...n, clave: libre(n.nombre, deNivel) });
  const sitio = niveles.some(n => n.clave === d.config.nivel_sitio) ? d.config.nivel_sitio : niveles.at(-1)?.clave ?? null;
  const campos = d.campos.map(c => ({ ...c }));
  for (const c of campos) if (!c.clave) { c.clave = libre(c.etiqueta, new Set(campos.filter(x => x.entidad === c.entidad).map(x => x.clave))); c.fuente = `attributes.${c.clave}`; }
  return { ...d, campos, config: { ...d.config, niveles, nivel_sitio: sitio } };
}

function Editor({ v, recargar }: { v: VersionPlantilla; recargar: () => void }) {
  const ir = useNavigate(), { ocupado, error, intentar } = useEnvio();
  const [d, setD] = useState(v.definicion);
  const [guardado, setGuardado] = useState(v.definicion);
  const [aviso, setAviso] = useState('');
  const pendiente = d !== guardado, c = d.config, base = `/templates/${encodeURIComponent(v.codigo)}`;
  const config = (o: Partial<Definicion['config']>) => setD(x => ({ ...x, config: { ...x.config, ...o } }));
  const fases = d.flujos.flatMap(f => f.fases), conActivos = c.modulos.includes('activos');

  useEffect(() => {
    if (!pendiente) return;
    const avisar = (e: BeforeUnloadEvent) => e.preventDefault();
    addEventListener('beforeunload', avisar);
    return () => removeEventListener('beforeunload', avisar);
  }, [pendiente]);
  const bloqueo = useBlocker(pendiente && !ocupado);
  useEffect(() => {
    if (bloqueo.state === 'blocked') { if (confirm('Hay cambios sin guardar. ¿Salir y perderlos?')) bloqueo.proceed(); else bloqueo.reset(); }
  }, [bloqueo]);

  const guardar = async () => {
    const listo = preparar(d);
    await enviar('PUT', base + '/draft', listo);
    setD(listo);
    setGuardado(listo);
  };
  // Las fases cambian de orden y de vecinas: sus avances se recalculan con cada cambio.
  const cambiarFases = (i: number, fs: FasePlantilla[], atras: Set<string>) => setD(x => ({
    ...x, flujos: poner(x.flujos, i, { fases: fs.map((f, n) => ({ ...f, siguientes: [...(n && atras.has(f.codigo) ? [fs[n - 1]!.codigo] : []), ...(n < fs.length - 1 ? [fs[n + 1]!.codigo] : [])] })) }),
  }));

  return (
    <form className="formulario" onSubmit={e => { e.preventDefault(); setAviso(''); void intentar(async () => { await guardar(); setAviso('Borrador guardado.'); }); }}>
      <div className="fila entre">
        <div><h1>{v.definicion.nombre}</h1><p className="suave">{v.publicada ? `Versión ${v.version}, publicada. Ya no se puede editar.` : `Versión ${v.version}, en borrador. Los proyectos podrán usarla cuando la publiques.`}</p></div>
        <div className="fila">
          <Link className="boton segundo" to="/plantillas">Volver</Link>
          {v.publicada
            ? <button type="button" className="boton" disabled={ocupado} onClick={() => void intentar(async () => { const r = await enviar<{ version: number }>('POST', base + '/draft'); ir(enlace(v.codigo, r.version)); })}>Crear versión nueva</button>
            : (
              <>
                <button type="submit" className="boton segundo" disabled={ocupado || !pendiente}>Guardar borrador</button>
                <button type="button" className="boton" disabled={ocupado} onClick={e => { if (e.currentTarget.form?.reportValidity()) void intentar(async () => { if (pendiente) await guardar(); await enviar('POST', base + '/publish'); recargar(); }); }}>Publicar</button>
              </>
            )}
        </div>
      </div>
      <AvisoError error={error} />
      <p role="status" className={aviso && !pendiente ? 'aviso-bien' : 'solo-lector'}>{!pendiente && aviso}</p>
      <fieldset disabled={v.publicada || ocupado}>
        <section className="bloque">
          <h2>General</h2>
          <div className="rejilla">
            <Entrada etiqueta="Nombre"><input required maxLength={120} value={d.nombre} onChange={e => setD({ ...d, nombre: e.target.value })} /></Entrada>
            <Entrada etiqueta="Sector"><input required maxLength={120} value={c.sector} onChange={e => config({ sector: e.target.value })} /></Entrada>
            {conActivos && <Entrada etiqueta="Tipo de activo"><input required maxLength={120} value={c.tipo_activo} onChange={e => config({ tipo_activo: e.target.value })} /></Entrada>}
            <Entrada etiqueta="Qué se cuenta" nota="Palabra en plural: equipos, tiendas, tareas."><input required maxLength={40} value={c.unidad} onChange={e => config({ unidad: e.target.value })} /></Entrada>
            {conActivos && <Entrada etiqueta="Avisar garantías que vencen en (días)"><input type="number" required min={0} max={3650} value={c.dias_por_vencer} onChange={e => config({ dias_por_vencer: e.target.valueAsNumber || 0 })} /></Entrada>}
            {c.modulos.includes('inventario') && <Entrada etiqueta="Avisar existencias iguales o menores a"><input type="number" required min={0} value={c.existencia_minima} onChange={e => config({ existencia_minima: e.target.valueAsNumber || 0 })} /></Entrada>}
          </div>
        </section>
        <section className="bloque">
          <h2>Módulos</h2>
          <div className="casillas">{MODULOS.map(m => <Casilla key={m.id} marcada={c.modulos.includes(m.id)} alCambiar={x => config({ modulos: x ? [...c.modulos, m.id] : c.modulos.filter(y => y !== m.id) })}>{m.nombre}</Casilla>)}</div>
        </section>
        {GRUPOS.map(([entidad, titulo]) => {
          const propios = d.campos.filter(x => x.entidad === entidad);
          if (entidad === 'asset' ? !conActivos : entidad === 'order' && conActivos && !propios.length) return null;
          return (
            <section key={entidad} className="bloque">
              <h2>{titulo}</h2>
              <Filas items={propios} cambiar={xs => setD({ ...d, campos: [...d.campos.filter(x => x.entidad !== entidad), ...xs] })} nombre={x => x.etiqueta || 'campo nuevo'}
                agregar={entidad === 'order' && conActivos ? undefined : { texto: 'Agregar campo', crear: () => ({ entidad, clave: '', etiqueta: '', fuente: '', tipo: 'text' as const, obligatorio: false, opciones: [] }) }}>
                {(x, i) => {
                  const sistema = !!x.fuente && !x.fuente.startsWith('attributes.');
                  const cambiar = (o: Partial<CampoPlantilla>) => setD({ ...d, campos: [...d.campos.filter(y => y.entidad !== entidad), ...poner(propios, i, o)] });
                  return (
                    <>
                      <Entrada etiqueta="Nombre del campo"><input required maxLength={120} value={x.etiqueta} onChange={e => cambiar({ etiqueta: e.target.value })} /></Entrada>
                      {sistema ? <p className="suave chico">Dato del sistema</p> : (
                        <>
                          <Entrada etiqueta="Tipo"><select value={x.tipo} onChange={e => cambiar({ tipo: e.target.value as CampoPlantilla['tipo'], opciones: [] })}>{Object.entries(TIPOS).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Entrada>
                          {x.tipo === 'choice' && <Opciones valor={x.opciones} alCambiar={opciones => cambiar({ opciones })} />}
                          <Casilla marcada={x.obligatorio} alCambiar={obligatorio => cambiar({ obligatorio })}>Obligatorio</Casilla>
                        </>
                      )}
                    </>
                  );
                }}
              </Filas>
            </section>
          );
        })}
        {conActivos && <section className="bloque">
          <h2>Niveles de ubicación</h2>
          <p className="suave chico">De mayor a menor. Cada activo ocupa un lugar del último nivel.</p>
          <Filas items={c.niveles} cambiar={niveles => config({ niveles })} nombre={x => x.nombre || 'nivel nuevo'} agregar={c.niveles.length < 6 ? { texto: 'Agregar nivel', crear: () => ({ clave: '', nombre: '' }) } : undefined}>
            {(x, i) => <Entrada etiqueta="Nombre del nivel"><input required maxLength={40} value={x.nombre} onChange={e => config({ niveles: poner(c.niveles, i, { nombre: e.target.value }) })} /></Entrada>}
          </Filas>
        </section>}
        <section className="bloque">
          <h2>{conActivos ? 'Estados del activo en el proyecto' : 'Estados de la orden'}</h2>
          <p className="suave chico">{conActivos ? 'Los estados terminados cuentan para el avance físico.' : 'Una orden cerrada toma el primer estado terminado.'}</p>
          <Filas items={c.estados} cambiar={estados => config({ estados })} nombre={x => x.nombre || 'estado nuevo'} minimo={2} agregar={{ texto: 'Agregar estado', crear: () => ({ nombre: '', tono: 'curso' as const, terminado: false }) }}>
            {(x, i) => {
              const cambiar = (o: Partial<typeof x>) => config({ estados: poner(c.estados, i, o) });
              return (
                <>
                  <Entrada etiqueta="Nombre del estado"><input required maxLength={120} value={x.nombre} onChange={e => cambiar({ nombre: e.target.value })} /></Entrada>
                  <Entrada etiqueta="Color"><select value={x.tono} onChange={e => cambiar({ tono: e.target.value as typeof x.tono })}>{Object.entries(TONOS).map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></Entrada>
                  <Casilla marcada={x.terminado} alCambiar={terminado => cambiar({ terminado })}>Terminado</Casilla>
                </>
              );
            }}
          </Filas>
        </section>
        {d.flujos.map((f, i) => {
          const atras = new Set(f.fases.filter((_, n) => vuelve(f.fases, n)).map(x => x.codigo));
          return (
            <section key={i} className="bloque">
              <div className="fila entre" style={{ alignItems: 'end' }}>
                <Entrada etiqueta="Flujo de trabajo"><input required maxLength={120} value={f.nombre} onChange={e => setD({ ...d, flujos: poner(d.flujos, i, { nombre: e.target.value }) })} /></Entrada>
                <Entrada etiqueta={conActivos ? 'Estado del activo mientras lo recorre' : 'Estado de la orden mientras lo recorre'}>
                  <select value={f.estado ?? ''} onChange={e => setD({ ...d, flujos: poner(d.flujos, i, { estado: e.target.value || null }) })}>
                    <option value="">Según la fase</option>
                    {f.estado && !c.estados.some(x => x.nombre === f.estado && !x.terminado) && <option value={f.estado}>El estado elegido ya no sirve</option>}
                    {c.estados.filter(x => x.nombre && !x.terminado).map((x, k) => <option key={k}>{x.nombre}</option>)}
                  </select>
                </Entrada>
                <button type="button" className="boton segundo" disabled={d.flujos.length === 1} onClick={() => setD({ ...d, flujos: d.flujos.filter((_, j) => j !== i) })}>Quitar flujo</button>
              </div>
              {(conActivos || f.sustituye) && <Casilla marcada={f.sustituye} alCambiar={sustituye => setD({ ...d, flujos: poner(d.flujos, i, { sustituye }) })}>Termina con un activo nuevo en lugar del actual</Casilla>}
              <Filas items={f.fases} cambiar={xs => cambiarFases(i, xs, atras)} nombre={x => x.nombre || 'fase nueva'} minimo={1} agregar={{ texto: 'Agregar fase', crear: faseNueva }}>
                {(x, n) => (
                  <>
                    <Entrada etiqueta={`Fase ${n + 1}`}><input required maxLength={120} value={x.nombre} onChange={e => setD({ ...d, flujos: poner(d.flujos, i, { fases: poner(f.fases, n, { nombre: e.target.value }) }) })} /></Entrada>
                    {n > 0 && <Casilla marcada={atras.has(x.codigo)} alCambiar={si => { const s = new Set(atras); if (si) s.add(x.codigo); else s.delete(x.codigo); cambiarFases(i, f.fases, s); }}>Puede volver a la anterior</Casilla>}
                    {n > 0 && <Casilla marcada={x.requiere_autorizacion} alCambiar={si => setD({ ...d, flujos: poner(d.flujos, i, { fases: poner(f.fases, n, { requiere_autorizacion: si }) }) })}>Exige autorización</Casilla>}
                  </>
                )}
              </Filas>
            </section>
          );
        })}
        <button type="button" className="boton segundo agregar" onClick={() => setD({ ...d, flujos: [...d.flujos, { nombre: '', estado: null, sustituye: false, fases: [faseNueva()] }] })}><Icono nombre="mas" />Agregar flujo</button>
        {(conActivos || c.aprobacion) && <section className="bloque">
          <h2>Aprobación</h2>
          <p className="suave chico">Las órdenes no pasan de esta fase sin una evaluación aprobada, y se cuentan en Inicio.</p>
          <div className="rejilla">
            <Entrada etiqueta="Fase que espera aprobación">
              <select value={c.aprobacion?.fase ?? ''} onChange={e => config({ aprobacion: e.target.value ? { titulo: 'Órdenes por aprobar', detalle: 'Esperan una decisión.', ...c.aprobacion, fase: e.target.value } : null })}>
                <option value="">Ninguna</option>
                {c.aprobacion && !fases.some(x => x.codigo === c.aprobacion!.fase) && <option value={c.aprobacion.fase}>La fase elegida ya no existe</option>}
                {d.flujos.map((f, i) => <optgroup key={i} label={f.nombre}>{f.fases.map(x => <option key={x.codigo} value={x.codigo}>{x.nombre}</option>)}</optgroup>)}
              </select>
            </Entrada>
            {c.aprobacion && (
              <>
                <Entrada etiqueta="Título"><input required maxLength={120} value={c.aprobacion.titulo} onChange={e => config({ aprobacion: { ...c.aprobacion!, titulo: e.target.value } })} /></Entrada>
                <Entrada etiqueta="Explicación"><input required maxLength={120} value={c.aprobacion.detalle} onChange={e => config({ aprobacion: { ...c.aprobacion!, detalle: e.target.value } })} /></Entrada>
              </>
            )}
          </div>
        </section>}
        <section className="bloque">
          <h2>Cierre de la orden</h2>
          <p className="suave chico">Una orden no se cierra hasta que pasan todas las pruebas y tiene sus evidencias con archivo.</p>
          <div className="rejilla">
            <Opciones etiqueta="Pruebas" valor={c.cierre.pruebas} alCambiar={pruebas => config({ cierre: { ...c.cierre, pruebas } })} />
            <Entrada etiqueta="Evidencias con archivo"><input type="number" required min={1} max={20} value={c.cierre.evidencias || ''} onChange={e => config({ cierre: { ...c.cierre, evidencias: Number(e.target.value) } })} /></Entrada>
          </div>
        </section>
      </fieldset>
    </form>
  );
}

/** Se escribe como texto y se separa al salir, para poder teclear comas y espacios con libertad. */
function Opciones({ etiqueta = 'Opciones', valor, alCambiar }: { etiqueta?: string; valor: string[]; alCambiar: (v: string[]) => void }) {
  const [texto, setTexto] = useState(valor.join(', '));
  const separar = (t: string) => t.split(',').map(x => x.trim()).filter(Boolean);
  // Si la fila cambió de lugar, el texto debe ser el de su nuevo contenido.
  useEffect(() => setTexto(t => separar(t).join() === valor.join() ? t : valor.join(', ')), [valor]);
  return (
    <Entrada etiqueta={etiqueta} nota="Separadas por comas.">
      <input required value={texto} onChange={e => { setTexto(e.target.value); alCambiar(separar(e.target.value)); }} />
    </Entrada>
  );
}
