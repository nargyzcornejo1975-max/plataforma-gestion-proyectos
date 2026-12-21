import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { ErrorApi, type CampoPlantilla, type ValorCampo } from '../api';

/** Etiqueta, control y mensaje. El control va dentro de la etiqueta, así se asocian sin identificadores. */
export function Entrada({ etiqueta, opcional, nota, error, children }: { etiqueta: string; opcional?: boolean; nota?: ReactNode; error?: string; children: ReactNode }) {
  return (
    <label className={`entrada${error ? ' con-error' : ''}`}>
      <span>{etiqueta}{opcional && <span className="suave"> (opcional)</span>}</span>
      <span className="campo">{children}</span>
      {error ? <span className="error chico">{error}</span> : nota && <span className="suave chico">{nota}</span>}
    </label>
  );
}

export const Casilla = ({ marcada, alCambiar, children, disabled }: { marcada: boolean; alCambiar: (v: boolean) => void; children: ReactNode; disabled?: boolean }) => (
  <label className="casilla"><input type="checkbox" checked={marcada} disabled={disabled} onChange={e => alCambiar(e.target.checked)} /><span>{children}</span></label>
);

/** Texto con sugerencias: se puede elegir una o escribir otra. */
export function ConSugerencias({ valor, opciones, alCambiar, alSalir, obligatorio = true }: { valor: string; opciones: string[]; alCambiar: (v: string) => void; alSalir?: () => void; obligatorio?: boolean }) {
  const id = useId();
  return (
    <>
      <input list={id} value={valor} required={obligatorio} maxLength={120} autoComplete="off" onChange={e => alCambiar(e.target.value)} onBlur={alSalir} onKeyDown={e => { if (e.key === 'Enter') alSalir?.(); }} />
      <datalist id={id}>{opciones.map(o => <option key={o} value={o} />)}</datalist>
    </>
  );
}

/** Lo mismo para un formulario que se lee al enviarlo, sin guardar lo escrito en cada tecla. */
export function ConSugerenciasLibre({ nombre, opciones }: { nombre: string; opciones: string[] }) {
  const id = useId();
  return <><input name={nombre} list={id} required maxLength={120} autoComplete="off" /><datalist id={id}>{opciones.map(o => <option key={o} value={o} />)}</datalist></>;
}

/** Dibuja un campo definido en la plantilla según su tipo. */
export function CampoDinamico({ campo: c, valor, alCambiar, error }: { campo: CampoPlantilla; valor: ValorCampo; alCambiar: (v: ValorCampo) => void; error?: string }) {
  const comun = { required: c.obligatorio, value: valor === null || valor === undefined ? '' : String(valor) };
  const numero = c.tipo === 'integer' || c.tipo === 'number' || c.tipo === 'money';
  const lista = c.tipo === 'choice' ? c.opciones : c.tipo === 'boolean' ? ['Sí', 'No'] : null;
  return (
    <Entrada etiqueta={c.etiqueta} opcional={!c.obligatorio} error={error}>
      {lista ? (
        <select required={c.obligatorio} value={c.tipo === 'boolean' ? (valor === true ? 'Sí' : valor === false ? 'No' : '') : comun.value}
          onChange={e => alCambiar(e.target.value === '' ? null : c.tipo === 'boolean' ? e.target.value === 'Sí' : e.target.value)}>
          <option value="">Elige una opción</option>
          {lista.map(o => <option key={o}>{o}</option>)}
        </select>
      ) : (
        <input {...comun} type={numero ? 'number' : c.tipo === 'date' ? 'date' : 'text'} step={numero ? (c.tipo === 'integer' ? 1 : 'any') : undefined}
          onChange={e => alCambiar(e.target.value === '' ? null : numero ? Number(e.target.value) : e.target.value)} />
      )}
    </Entrada>
  );
}

/** Estado de un envío: evita el doble clic y reparte los errores que devuelve el servidor. */
export function useEnvio() {
  const [ocupado, setOcupado] = useState(false);
  const [error, setError] = useState<ErrorApi | null>(null);
  const enviando = useRef(false);
  const intentar = async (fn: () => Promise<void>) => {
    if (enviando.current) return;
    enviando.current = true;
    setOcupado(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof ErrorApi ? e : new ErrorApi(0, 'No se pudo guardar. Inténtalo de nuevo.'));
    } finally {
      enviando.current = false;
      setOcupado(false);
    }
  };
  return { ocupado, error, intentar, campo: (n: string) => error?.campos[n] };
}

/** Muestra el error y lleva el foco hasta él, para que no pase inadvertido en un formulario largo. */
export function AvisoError({ error }: { error: ErrorApi | null }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { if (error) ref.current?.focus(); }, [error]);
  return error && <div ref={ref} tabIndex={-1} role="alert" className="aviso-error"><b>No se guardó.</b> {error.message}</div>;
}

export const claveDe = (texto: string, separador = '_', largo = 40) =>
  texto.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, separador).slice(0, largo).replace(new RegExp(`^${separador}+|${separador}+$`, 'g'), '');
