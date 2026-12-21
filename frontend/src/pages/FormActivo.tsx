import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { consulta, enviar, useApi, type FormularioActivo, type ValoresActivo } from '../api';
import { AvisoError, CampoDinamico, ConSugerencias, Entrada, useEnvio } from '../components/formulario';
import { useMarco, useProyecto } from '../components/Marco';
import { Carga } from '../components/piezas';

/** Registrar y editar comparten formulario: la plantilla del proyecto decide qué campos lleva. */
export function FormActivo() {
  const p = useProyecto(), { activo } = useParams();
  const form = useApi<FormularioActivo>(`/projects/${p.id}/asset-form${consulta({ activo })}`);
  return (
    <>
      <h1>{activo ? `Editar ${activo}` : 'Registrar activo'}</h1>
      <Carga de={form}>{f => <Formulario key={activo ?? ''} f={f} activo={activo} />}</Carga>
    </>
  );
}

function Nivel({ base, nombre, anteriores, valor, alCambiar }: { base: string; nombre: string; anteriores: string[]; valor: string; alCambiar: (v: string) => void }) {
  const listo = anteriores.every(Boolean), q = new URLSearchParams(anteriores.map(x => ['ruta', x]));
  const r = useApi<{ items: string[] }>(listo ? `${base}/places${q.size ? '?' + q : ''}` : null);
  const [texto, setTexto] = useState(valor);
  const opciones = listo ? r.datos?.items ?? [] : [], escrito = texto.trim();
  const nuevo = listo && r.datos && !r.cargando && escrito && !opciones.some(o => o.toLowerCase() === escrito.toLowerCase());
  return (
    <Entrada etiqueta={nombre} nota={nuevo ? 'No existe todavía: se creará al guardar.' : undefined}>
      {/* Al salir del campo se fija el valor; así no se consulta el nivel siguiente con cada letra. */}
      <ConSugerencias valor={texto} opciones={opciones} alCambiar={setTexto} alSalir={() => { if (escrito !== valor) alCambiar(escrito); }} />
    </Entrada>
  );
}

function Formulario({ f, activo }: { f: FormularioActivo; activo?: string }) {
  const p = useProyecto(), { refrescar } = useMarco(), ir = useNavigate(), base = `/projects/${p.id}`;
  const { ocupado, error, intentar, campo } = useEnvio();
  const [v, setV] = useState<ValoresActivo>(f.valores ?? { serie: '', fabricante: '', modelo: '', ubicacion: f.niveles.map(() => ''), prioridad: 'Media', instalado: null, objetivo: null, atributos: {} });
  const [clave, setClave] = useState('');
  const [flujo, setFlujo] = useState(f.flujos.length === 1 ? f.flujos[0]! : '');
  const cambiar = (o: Partial<ValoresActivo>) => setV(x => ({ ...x, ...o }));

  const guardar = (e: FormEvent) => {
    e.preventDefault();
    void intentar(async () => {
      const r = activo
        ? await enviar<{ id: string }>('PUT', `${base}/assets/${encodeURIComponent(activo)}`, v)
        : await enviar<{ id: string }>('POST', `${base}/assets`, { ...v, flujo, clave: clave.trim() || null });
      refrescar();
      ir(`${p.ruta}/activos${consulta({ nodo: r.id })}`);
    });
  };

  return (
    <form className="formulario" onSubmit={guardar}>
      <AvisoError error={error} />
      <section className="bloque">
        <h2>{f.tipo}</h2>
        <div className="rejilla">
          <Entrada etiqueta="Serie" error={campo('serie')}><input required maxLength={120} autoFocus value={v.serie} onChange={e => cambiar({ serie: e.target.value })} /></Entrada>
          {!activo && (
            <Entrada etiqueta="Clave" opcional nota="Si la dejas vacía, se genera una." error={campo('clave')}>
              <input maxLength={30} pattern="[A-Za-z0-9][A-Za-z0-9\-]*" title="Letras sin acento, números y guiones" value={clave} onChange={e => setClave(e.target.value.toUpperCase())} />
            </Entrada>
          )}
          <Entrada etiqueta="Modelo" error={campo('modelo')}>
            <ConSugerencias valor={v.modelo} opciones={[...new Set(f.modelos.map(m => m.nombre))]} alCambiar={modelo => {
              const iguales = f.modelos.filter(m => m.nombre === modelo);
              cambiar({ modelo, ...(iguales.length === 1 ? { fabricante: iguales[0]!.fabricante } : {}) });
            }} />
          </Entrada>
          <Entrada etiqueta="Fabricante" error={campo('fabricante')}>
            <ConSugerencias valor={v.fabricante} opciones={[...new Set(f.modelos.map(m => m.fabricante))]} alCambiar={fabricante => cambiar({ fabricante })} />
          </Entrada>
          <Entrada etiqueta="Fecha de instalación" opcional={!f.obligatorios.includes('instalado')} error={campo('instalado')}>
            <input type="date" required={f.obligatorios.includes('instalado')} value={v.instalado ?? ''} onChange={e => cambiar({ instalado: e.target.value || null })} />
          </Entrada>
          {f.campos.map(c => (
            <CampoDinamico key={c.clave} campo={c} valor={v.atributos[c.clave] ?? null} alCambiar={x => cambiar({ atributos: { ...v.atributos, [c.clave]: x } })} error={campo(`atributos.${c.clave}`)} />
          ))}
        </div>
      </section>
      <section className="bloque">
        <h2>Ubicación</h2>
        <div className="rejilla">
          {f.niveles.map((n, i) => (
            <Nivel key={n} base={base} nombre={n} anteriores={v.ubicacion.slice(0, i)} valor={v.ubicacion[i] ?? ''} alCambiar={x => setV(a => ({ ...a, ubicacion: a.ubicacion.map((y, j) => j === i ? x : y) }))} />
          ))}
        </div>
        {campo('ubicacion') && <p className="error">{campo('ubicacion')}</p>}
      </section>
      <section className="bloque">
        <h2>En este proyecto</h2>
        <div className="rejilla">
          {!activo && (
            <Entrada etiqueta="Flujo de trabajo" nota="Empieza en la primera fase del flujo." error={campo('flujo')}>
              <select required value={flujo} onChange={e => setFlujo(e.target.value)}><option value="">Elige un flujo</option>{f.flujos.map(x => <option key={x}>{x}</option>)}</select>
            </Entrada>
          )}
          <Entrada etiqueta="Prioridad"><select value={v.prioridad} onChange={e => cambiar({ prioridad: e.target.value })}>{['Alta', 'Media', 'Baja'].map(x => <option key={x}>{x}</option>)}</select></Entrada>
          <Entrada etiqueta="Fecha objetivo" opcional={!f.obligatorios.includes('objetivo')} error={campo('objetivo')}>
            <input type="date" required={f.obligatorios.includes('objetivo')} value={v.objetivo ?? ''} onChange={e => cambiar({ objetivo: e.target.value || null })} />
          </Entrada>
        </div>
      </section>
      <div className="fila">
        <button type="submit" className="boton" disabled={ocupado}>{ocupado ? 'Guardando' : activo ? 'Guardar cambios' : 'Registrar activo'}</button>
        <Link className="boton segundo" to={`${p.ruta}/activos${consulta({ nodo: activo })}`}>Cancelar</Link>
      </div>
    </form>
  );
}
