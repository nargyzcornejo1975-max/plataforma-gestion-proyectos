import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { consulta, enviar, useApi, type FormularioOrden, type ValorCampo } from '../api';
import { Motivo, leer } from '../components/flujo';
import { AvisoError, CampoDinamico, Entrada, useEnvio } from '../components/formulario';
import { useMarco, useProyecto, rutaOrden } from '../components/Marco';
import { Carga } from '../components/piezas';

/** Crear o editar una orden que no trata de un activo. La plantilla decide los flujos y los campos. */
export function FormOrden() {
  const p = useProyecto(), { orden } = useParams();
  const form = useApi<FormularioOrden>(`/projects/${p.id}/order-form${consulta({ orden })}`);
  return (
    <>
      <h1>{orden ? `Editar ${orden}` : 'Crear orden'}</h1>
      <Carga de={form}>{f => <Formulario key={orden ?? ''} f={f} orden={orden} />}</Carga>
    </>
  );
}

function Formulario({ f, orden }: { f: FormularioOrden; orden?: string }) {
  const p = useProyecto(), { actualizar } = useMarco(), ir = useNavigate(), base = `/projects/${p.id}/orders`;
  const { ocupado, error, intentar, campo } = useEnvio();
  const [atributos, setAtributos] = useState<Record<string, ValorCampo>>(f.valores?.atributos ?? {});
  const guardar = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const x = e.currentTarget, datos = { titulo: leer(x, 'titulo'), prioridad: leer(x, 'prioridad'), atributos };
    void intentar(async () => {
      const r = orden
        ? await enviar<{ id: string }>('PUT', `${base}/${encodeURIComponent(orden)}`, datos)
        : await enviar<{ id: string }>('POST', base, { ...datos, flujo: leer(x, 'flujo'), motivo: leer(x, 'motivo') });
      actualizar();
      ir(rutaOrden(p, r.id));
    });
  };
  return (
    <form className="formulario" onSubmit={guardar}>
      <AvisoError error={error} />
      <section className="bloque">
        <h2>Qué hay que hacer</h2>
        <Entrada etiqueta="Título" error={campo('titulo')}><input name="titulo" required minLength={3} maxLength={200} autoFocus autoComplete="off" defaultValue={f.valores?.titulo} /></Entrada>
        <div className="rejilla">
          {!orden && (
            <Entrada etiqueta="Flujo de trabajo" nota="Empieza en la primera fase del flujo." error={campo('flujo')}>
              <select name="flujo" required defaultValue={f.flujos.length === 1 ? f.flujos[0] : ''}><option value="">Elige un flujo</option>{f.flujos.map(x => <option key={x}>{x}</option>)}</select>
            </Entrada>
          )}
          <Entrada etiqueta="Prioridad"><select name="prioridad" defaultValue={f.valores?.prioridad ?? 'Media'}>{['Alta', 'Media', 'Baja'].map(x => <option key={x}>{x}</option>)}</select></Entrada>
          {f.campos.map(c => (
            <CampoDinamico key={c.clave} campo={c} valor={atributos[c.clave] ?? null} alCambiar={v => setAtributos(a => ({ ...a, [c.clave]: v }))} error={campo(`atributos.${c.clave}`)} />
          ))}
          {!orden && <Motivo />}
        </div>
      </section>
      <div className="fila">
        <button type="submit" className="boton" disabled={ocupado}>{ocupado ? 'Guardando' : orden ? 'Guardar cambios' : 'Crear orden'}</button>
        <Link className="boton segundo" to={orden ? rutaOrden(p, orden) : p.ruta + (p.modulos.includes('ordenes') ? '/ordenes' : '/proyectos')}>Cancelar</Link>
      </div>
    </form>
  );
}
