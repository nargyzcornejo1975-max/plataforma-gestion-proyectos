import { useState } from 'react';
import { useApi, type Inventario as TInventario } from '../api';
import { Accion, leer, Motivo, useAccion } from '../components/flujo';
import { Entrada } from '../components/formulario';
import { useProyecto } from '../components/Marco';
import { Leyenda, Reparto, type Parte } from '../components/graficas';
import { Carga } from '../components/piezas';
import { useSesion } from '../components/Sesion';
import { numero } from '../formato';

const VISTAS = { disponible: 'Libres', apartado: 'Apartadas', fisico: 'Todas' } as const;
const sinAcentos = (t: string) => t.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

/** Una fila por pieza y una columna por bodega. Elegir una cantidad muestra su detalle. */
function Existencias({ d }: { d: TInventario }) {
  const [texto, setTexto] = useState(''), [tipo, setTipo] = useState(''), [ver, setVer] = useState<keyof typeof VISTAS>('disponible'), [elegida, setElegida] = useState('');
  const bodegas = [...new Map(d.items.map(x => [x.lugarId, x.lugar]))].sort((a, b) => a[1].localeCompare(b[1], 'es'));
  const tipos = [...new Set(d.items.map(x => x.categoria))].sort((a, b) => a.localeCompare(b, 'es')), busca = sinAcentos(texto.trim());
  const filas = new Map<string, TInventario['items']>();
  for (const x of d.items) if ((!tipo || x.categoria === tipo) && sinAcentos(`${x.clave} ${x.articulo}`).includes(busca)) filas.set(x.clave, [...filas.get(x.clave) ?? [], x]);
  const visibles = [...filas.values()].flat(), suma = (xs: TInventario['items']) => xs.reduce((a, x) => a + x[ver], 0), x = visibles.find(y => y.id === elegida);
  const partes: Parte[] = x ? [{ nombre: 'Libres', valor: x.disponible, texto: numero(x.disponible), tono: 'hecho' }, { nombre: 'Apartadas', valor: x.apartado, texto: numero(x.apartado), tono: 'curso' }] : [];
  return (
    <section className="bloque informe">
      <div className="rejilla">
        <Entrada etiqueta="Buscar pieza"><input type="search" placeholder="Clave o nombre" value={texto} onChange={e => setTexto(e.target.value)} autoComplete="off" /></Entrada>
        <Entrada etiqueta="Tipo"><select value={tipo} onChange={e => setTipo(e.target.value)}><option value="">Todos</option>{tipos.map(t => <option key={t}>{t}</option>)}</select></Entrada>
        <div className="control"><b className="chico">Piezas que se cuentan</b><div className="opciones" role="group" aria-label="Piezas que se cuentan">{(Object.keys(VISTAS) as (keyof typeof VISTAS)[]).map(k => <button type="button" key={k} aria-pressed={k === ver} onClick={() => setVer(k)}>{VISTAS[k]}</button>)}</div></div>
      </div>
      <p className="suave chico" role="status">{numero(filas.size)} {filas.size === 1 ? 'pieza' : 'piezas'} en la lista, {numero(suma(visibles))} unidades {ver === 'fisico' ? 'en total' : VISTAS[ver].toLowerCase()}.</p>
      {filas.size === 0 ? <p>Ninguna pieza coincide. <button type="button" className="enlace" onClick={() => { setTexto(''); setTipo(''); }}>Quitar filtros</button></p> : (
        <div className="desliza"><table className="existencias">
          <thead><tr><th>Pieza</th>{bodegas.map(([id, n]) => <th key={id}>{n}</th>)}<th className="cifra">Total</th></tr></thead>
          <tbody>{[...filas].map(([clave, xs]) => (
            <tr key={clave}>
              <th scope="row">{xs[0]!.articulo}<small>{clave}, {xs[0]!.categoria}</small></th>
              {bodegas.map(([id, n]) => { const y = xs.find(z => z.lugarId === id); return <td key={id}>{y && <button type="button" className={y.bajo ? 'poca' : undefined} aria-pressed={y.id === elegida} aria-label={`${y.articulo}, ${n}: ${numero(y[ver])}${y.bajo ? ', quedan pocas libres' : ''}`} onClick={() => setElegida(y.id === elegida ? '' : y.id)}>{numero(y[ver])}</button>}</td>; })}
              <td className="cifra"><b>{numero(suma(xs))}</b></td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
      {x && (
        <div className="informe" aria-live="polite">
          <h2>{x.articulo}, {x.lugar}</h2>
          <Reparto partes={partes} total={x.fisico} alto={26} />
          <Leyenda partes={partes} conValor />
          <p className="suave chico">{numero(x.fisico)} en total.{x.bajo && ' Quedan pocas libres.'}{x.sinOrden > 0 && ` De las apartadas, ${numero(x.sinOrden)} ya venían así en los datos importados y todavía no están a nombre de una orden.`}</p>
        </div>
      )}
      <p className="suave chico">Elige una cantidad para ver su detalle. La línea roja indica que quedan {numero(d.minimo)} o menos libres.</p>
    </section>
  );
}

export function Inventario() {
  const p = useProyecto(), { puede } = useSesion(), base = `/projects/${p.id}`;
  const existencias = useApi<TInventario>(base + '/stock'), { hacer, mensajes, ocupado, campo } = useAccion(existencias.refrescar);
  const [articulo, setArticulo] = useState('');
  return (
    <>
      <h1>Inventario en bodega</h1>
      {mensajes}
      <Carga de={existencias}>
        {d => {
          const nuevo = articulo === 'nuevo' || !d.articulos.length;
          return (
            <>
              {puede('stock.write') && (
                <section className="bloque">
                  {d.lugares.length === 0 ? <p className="suave">Para agregar piezas hace falta un lugar. Se crean al registrar el primer activo.</p> : (
                    <Accion titulo="Agregar a bodega" alEnviar={f => hacer(f, base + '/stock-entries', {
                      ...(nuevo ? { nuevo: { nombre: leer(f, 'nombre'), categoria: leer(f, 'categoria'), costo: leer(f, 'costo'), moneda: leer(f, 'moneda') } } : { articulo }),
                      lugar: leer(f, 'lugar'), cantidad: Number(leer(f, 'cantidad')), motivo: leer(f, 'motivo'),
                    }, () => { setArticulo(''); return 'Piezas agregadas a bodega.'; })}>
                      <div className="rejilla">
                        <Entrada etiqueta="Pieza" error={campo('articulo')}>
                          <select required value={nuevo ? 'nuevo' : articulo} onChange={e => setArticulo(e.target.value)}>
                            <option value="">Elige una pieza</option>{d.articulos.map(a => <option key={a.id} value={a.id}>{a.nombre}</option>)}<option value="nuevo">Una pieza nueva</option>
                          </select>
                        </Entrada>
                        {nuevo && (
                          <>
                            <Entrada etiqueta="Nombre" error={campo('nuevo.nombre')}><input name="nombre" required maxLength={120} autoComplete="off" /></Entrada>
                            <Entrada etiqueta="Categoría" error={campo('nuevo.categoria')}><input name="categoria" required maxLength={40} autoComplete="off" /></Entrada>
                            <Entrada etiqueta="Costo por unidad" error={campo('nuevo.costo')}><input name="costo" type="number" required min={0} step="0.01" /></Entrada>
                            <Entrada etiqueta="Moneda" nota="Código de tres letras, como MXN." error={campo('nuevo.moneda')}><input name="moneda" required pattern="[A-Za-z]{3}" maxLength={3} autoComplete="off" /></Entrada>
                          </>
                        )}
                        <Entrada etiqueta="Bodega" error={campo('lugar')}><select name="lugar" required defaultValue=""><option value="">Elige una bodega</option>{d.lugares.map(l => <option key={l.id} value={l.id}>{l.nombre}</option>)}</select></Entrada>
                        <Entrada etiqueta="Cantidad" error={campo('cantidad')}><input name="cantidad" type="number" required min={1} max={1000000} /></Entrada>
                        <Motivo />
                      </div>
                      <button type="submit" className="boton" disabled={ocupado}>Guardar en bodega</button>
                    </Accion>
                  )}
                </section>
              )}
              {d.items.length === 0 ? <section className="bloque"><p className="suave">Todavía no hay piezas en bodega.</p></section> : <Existencias d={d} />}
              <section className="bloque">
                <h2>Últimos movimientos</h2>
                {d.movimientos.length === 0 ? <p className="suave" style={{ marginTop: 12 }}>Aún no hay movimientos hechos en la plataforma.</p> : (
                  <ul className="renglones" style={{ marginTop: 16 }}>{d.movimientos.map(m => (
                    <li key={m.id}><p className="fila entre"><b>{m.tipo}: {numero(Math.abs(m.cantidad))} de {m.articulo}, {m.lugar}</b><span className="suave">{m.fecha}</span></p><p className="suave">{m.por}: {m.motivo}. Quedaron {numero(m.disponible)} disponibles.</p></li>
                  ))}</ul>
                )}
              </section>
            </>
          );
        }}
      </Carga>
    </>
  );
}
