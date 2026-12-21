import { useState } from 'react';
import { useApi, type Anteriores, type CierreOrden, type Consulta, type FormularioActivo, type ValorCampo } from '../api';
import { numero } from '../formato';
import { Accion, leer, Motivo, useAccion } from './flujo';
import { CampoDinamico, ConSugerencias, Entrada } from './formulario';
import { Carga, Ficha } from './piezas';
import { useProyecto } from './Marco';
import { useSesion } from './Sesion';

type Accionar = ReturnType<typeof useAccion>;
const MB = 1024 * 1024;
const peso = (b: number) => b < MB ? `${numero(Math.max(1, Math.round(b / 1024)))} KB` : `${numero(Math.round(b / MB * 10) / 10)} MB`;

/** El archivo viaja en Base64 dentro del JSON, como el resto de las peticiones. */
const enBase64 = (f: File) => new Promise<string>((bien, mal) => {
  const l = new FileReader();
  l.onload = () => bien(String(l.result).split(',')[1] ?? '');
  l.onerror = () => mal(l.error);
  l.readAsDataURL(f);
});

function Subir({ base, maximo, accion }: { base: string; maximo: number; accion: Accionar }) {
  return (
    <Accion titulo="Agregar evidencia" alEnviar={x => {
      const f = new FormData(x).get('archivo') as File;
      const datos = { tipo: leer(x, 'tipo'), referencia: leer(x, 'referencia'), nombre: f.name };
      accion.hacer(x, base + '/evidence', async () => ({ ...datos, contenido: await enBase64(f) }), 'Evidencia guardada.');
    }}>
      <Entrada etiqueta="Archivo" nota={`PDF, JPG, PNG o WebP. Máximo ${peso(maximo)}.`} error={accion.campo('archivo')}>
        <input name="archivo" type="file" required accept=".pdf,.jpg,.jpeg,.png,.webp"
          onChange={e => e.target.setCustomValidity((e.target.files?.[0]?.size ?? 0) > maximo ? `El archivo supera el máximo de ${peso(maximo)}.` : '')} />
      </Entrada>
      <Entrada etiqueta="Tipo"><select name="tipo">{['Foto', 'Informe', 'Acta de aceptación', 'Otro'].map(t => <option key={t}>{t}</option>)}</select></Entrada>
      <Entrada etiqueta="Qué muestra"><input name="referencia" required minLength={3} maxLength={500} autoComplete="off" /></Entrada>
      <button type="submit" className="boton" disabled={accion.ocupado}>{accion.ocupado ? 'Guardando' : 'Guardar evidencia'}</button>
    </Accion>
  );
}

function Sustituir({ proyecto, base, accion }: { proyecto: string; base: string; accion: Accionar }) {
  const form = useApi<FormularioActivo>(`/projects/${proyecto}/asset-form`);
  const [modelo, setModelo] = useState(''), [fabricante, setFabricante] = useState('');
  const [atributos, setAtributos] = useState<Record<string, ValorCampo>>({});
  return (
    <Accion titulo="Registrar el equipo nuevo" alEnviar={x => accion.hacer(x, base + '/replacement',
      { serie: leer(x, 'serie'), clave: leer(x, 'clave') || null, modelo, fabricante, instalado: leer(x, 'instalado'), atributos, motivo: leer(x, 'motivo') },
      (r: { id: string; anterior: string }) => `${r.id} ocupa ahora el lugar de ${r.anterior}, que quedó dado de baja.`)}>
      <p>Ocupará el mismo lugar. El anterior queda dado de baja y conserva su ficha y su historial. No se puede deshacer.</p>
      <Carga de={form}>
        {f => (
          <div className="rejilla">
            <Entrada etiqueta="Serie" error={accion.campo('serie')}><input name="serie" required maxLength={120} autoComplete="off" /></Entrada>
            <Entrada etiqueta="Clave" opcional nota="Si la dejas vacía, se genera una." error={accion.campo('clave')}><input name="clave" maxLength={30} pattern="[A-Za-z0-9][A-Za-z0-9\-]*" title="Letras sin acento, números y guiones" autoComplete="off" /></Entrada>
            <Entrada etiqueta="Modelo" error={accion.campo('modelo')}>
              <ConSugerencias valor={modelo} opciones={[...new Set(f.modelos.map(m => m.nombre))]} alCambiar={v => {
                setModelo(v);
                const iguales = f.modelos.filter(m => m.nombre === v);
                if (iguales.length === 1) setFabricante(iguales[0]!.fabricante);
              }} />
            </Entrada>
            <Entrada etiqueta="Fabricante" error={accion.campo('fabricante')}><ConSugerencias valor={fabricante} opciones={[...new Set(f.modelos.map(m => m.fabricante))]} alCambiar={setFabricante} /></Entrada>
            <Entrada etiqueta="Fecha de instalación" error={accion.campo('instalado')}><input name="instalado" type="date" required /></Entrada>
            {f.campos.map(c => <CampoDinamico key={c.clave} campo={c} valor={atributos[c.clave] ?? null} alCambiar={v => setAtributos(a => ({ ...a, [c.clave]: v }))} error={accion.campo(`atributos.${c.clave}`)} />)}
          </div>
        )}
      </Carga>
      <Motivo etiqueta="Motivo de la sustitución" />
      <button type="submit" className="boton" disabled={accion.ocupado || !form.datos}>Sustituir equipo</button>
    </Accion>
  );
}

/** Evidencias, equipo nuevo, pruebas y cierre. El servidor dice qué falta; aquí solo se muestra. */
export function Cierre({ proyecto, orden, cierre, alCambiar }: { proyecto: string; orden: string; cierre: Consulta<CierreOrden>; alCambiar: () => void }) {
  const conActivos = useProyecto().modulos.includes('activos');
  const { puede } = useSesion(), base = `/projects/${proyecto}/orders/${encodeURIComponent(orden)}`;
  const evidencia = useAccion(alCambiar), cambio = useAccion(alCambiar), prueba = useAccion(alCambiar), final = useAccion(alCambiar);
  if (cierre.cargando) return <p className="suave" role="status">Cargando datos</p>;  // Lo que hay todavía es de otra orden.
  return (
    <Carga de={cierre}>
      {c => {
        const escribe = !c.cerrada && puede('orders.write');
        return (
          <>
            {c.sustitucion && (!c.cerrada || cambio.hay) && (
              <section className="historial" id="equipo" tabIndex={-1}>
                <h2>Equipo nuevo</h2>
                {cambio.mensajes}
                {c.sustitucion.hecha ? <p>La sustitución ya está registrada en esta orden.</p>
                  : c.sustitucion.bloqueo ? <p className="siguiente"><b>Todavía no se puede registrar.</b> {c.sustitucion.bloqueo}</p>
                    : escribe ? <Sustituir proyecto={proyecto} base={base} accion={cambio} /> : <p className="suave">Falta registrar el equipo que sustituye al anterior.</p>}
              </section>
            )}
            <section className="historial" id="evidencia" tabIndex={-1}>
              <h2>Evidencias</h2>
              {evidencia.mensajes}
              {c.evidencias.length === 0 && <p className="suave">Esta orden no tiene evidencias.</p>}
              {c.evidencias.map(x => (
                <div key={x.id} className="recurso">
                  <p className="fila entre"><b>{x.tipo}</b><span className="suave">{x.fecha}</span></p>
                  <p className="suave">{x.referencia}{x.por && `. ${x.por}`}</p>
                  {x.archivo
                    ? <a className="enlace" href={`/api/v1${base}/evidence/${encodeURIComponent(x.id)}/file`} download={x.archivo.nombre}>Descargar {x.archivo.nombre} ({peso(x.archivo.bytes)})</a>
                    : <p className="suave chico">Solo referencia, sin archivo.</p>}
                </div>
              ))}
              {escribe && <Subir base={base} maximo={c.archivoMaximo} accion={evidencia} />}
            </section>
            {(!c.cerrada || final.hay) && (
              <section className="historial" id="prueba" tabIndex={-1}>
                <h2>Pruebas y cierre</h2>
                {prueba.mensajes}{final.mensajes}
                {!c.cerrada && !c.enPruebas && <p className="suave">Las pruebas se registran cuando la orden llega a la fase previa al cierre.</p>}
                {c.enPruebas && c.pruebas.map(x => (
                  <div key={x.nombre} className="recurso">
                    <p className="fila entre"><b>{x.nombre}</b><span className="suave">{x.paso === null ? 'Sin probar' : `${x.paso ? 'Pasó' : 'No pasó'}, ${x.por}`}</span></p>
                    {x.nota && <p className="suave">{x.nota}</p>}
                    {escribe && (
                      <Accion titulo={x.paso === null ? 'Registrar resultado' : 'Repetir la prueba'} alEnviar={(f, e) => {
                        const paso = ((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value === 'si';
                        prueba.hacer(f, base + '/checks', { nombre: x.nombre, paso, nota: leer(f, 'nota') }, `${x.nombre}: ${paso ? 'pasó' : 'no pasó'}.`);
                      }}>
                        <Entrada etiqueta="Observaciones" nota="Obligatorias si no pasó." error={prueba.campo('nota')}><input name="nota" maxLength={500} autoComplete="off" /></Entrada>
                        <div className="fila">
                          <button type="submit" value="si" className="boton" disabled={prueba.ocupado}>Pasó</button>
                          <button type="submit" value="no" className="boton segundo" disabled={prueba.ocupado}>No pasó</button>
                        </div>
                      </Accion>
                    )}
                  </div>
                ))}
                {c.enPruebas && (c.faltan.length > 0
                  ? <div className="siguiente"><b>Todavía no se puede cerrar.</b><ul className="faltan">{c.faltan.map(x => <li key={x}>{x}</li>)}</ul></div>
                  : c.propia ? <p className="siguiente">Todo está completo. Como registraste las pruebas, debe cerrarla otra persona.</p>
                    : !puede('orders.close') ? <p className="siguiente">Todo está completo. Espera a que una persona autorizada la cierre.</p> : (
                      <Accion titulo="Cerrar la orden" abierta alEnviar={x => final.hacer(x, base + '/close', { motivo: leer(x, 'motivo'), horas: leer(x, 'horas') || null },
                        (r: { unidades: number }) => `Orden cerrada.${r.unidades ? ` Salieron del inventario ${numero(r.unidades)} unidades.` : ''} El avance del proyecto ya la cuenta.`)}>
                        <p>{conActivos ? 'El equipo contará como terminado y el material reservado saldrá del inventario.' : 'La orden contará como terminada.'} No se puede deshacer.</p>
                        <Entrada etiqueta="Horas trabajadas" opcional><input name="horas" type="number" min={0.25} max={9999} step={0.25} /></Entrada>
                        <Motivo etiqueta="Comentario de aceptación" />
                        <button type="submit" className="boton" disabled={final.ocupado}>Cerrar orden</button>
                      </Accion>
                    ))}
              </section>
            )}
          </>
        );
      }}
    </Carga>
  );
}

/** Equipos que ocuparon antes el mismo lugar. No aparece si nunca se sustituyó. */
export function EquiposAnteriores({ proyecto, activo }: { proyecto: string; activo: string }) {
  const { datos } = useApi<Anteriores>(`/projects/${proyecto}/assets/${encodeURIComponent(activo)}/previous`);
  return !datos?.items.length ? null : (
    <section className="historial">
      <h2>Equipo anterior</h2>
      {datos.items.map(x => (
        <div key={x.id} className="recurso">
          <p className="fila entre"><b>{x.id}</b><span className="suave">Baja: {x.baja}</span></p>
          <p className="suave">{x.modelo}, serie {x.serie}. {x.motivo} ({x.por}, orden {x.orden})</p>
          <details className="accion"><summary>Ver su ficha</summary><div className="dentro"><Ficha campos={[...x.campos, { etiqueta: 'Garantía', valor: x.garantia.vigencia }]} /></div></details>
        </div>
      ))}
    </section>
  );
}
