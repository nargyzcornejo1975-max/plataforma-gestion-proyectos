import type { Tono } from '../api';

/** Un trozo de una barra. `texto` es el importe o la cantidad ya escritos. */
export interface Parte { nombre: string; valor: number; texto: string; tono: Tono }

export const Leyenda = ({ partes, conValor }: { partes: Parte[]; conValor?: boolean }) => (
  <ul className="leyenda">{partes.map(x => <li key={x.nombre} className={`estado ${x.tono}`}><i />{x.nombre}{conValor && <b>{x.texto}</b>}</li>)}</ul>
);

/** Barra horizontal repartida. Lo que sobra hasta `total` queda en gris claro. */
export const Reparto = ({ partes, total, alto = 14 }: { partes: Parte[]; total: number; alto?: number }) => (
  <div className="reparto" style={{ height: alto }} role="img" aria-label={partes.map(x => `${x.nombre}: ${x.texto}`).join(', ')}>
    {partes.filter(x => x.valor > 0).map(x => <i key={x.nombre} className={x.tono} title={`${x.nombre}: ${x.texto}`} style={{ width: `${total > 0 ? x.valor / total * 100 : 0}%` }} />)}
  </div>
);

/** Cifras grandes sobre negro. Con `elegir`, cada una es un botón que cambia lo que se ve debajo. */
export function Franja({ cifras, elegida, elegir, nombre }: { cifras: { id: string; nombre: string; valor: string; error?: boolean }[]; elegida?: string; elegir?: (id: string) => void; nombre: string }) {
  return (
    <div className="franja" role="group" aria-label={nombre}>
      {cifras.map(c => elegir
        ? <button type="button" key={c.id} aria-pressed={c.id === elegida} onClick={() => elegir(c.id)}>{c.nombre} <b>{c.valor}</b></button>
        : <p key={c.id}>{c.nombre} <b>{c.valor}</b></p>)}
    </div>
  );
}

/** Una columna por lugar, repartida por partes. Se elige con clic o con el teclado. */
export function Columnas({ filas, elegida, elegir }: { filas: { id: string; nombre: string; total: string; partes: Parte[] }[]; elegida: string | undefined; elegir: (id: string) => void }) {
  const suma = (p: Parte[]) => p.reduce((a, x) => a + Math.max(0, x.valor), 0), tope = Math.max(1, ...filas.map(f => suma(f.partes)));
  return (
    <div className="desliza">
      <div className="columnas-lugar">
        {filas.map(f => (
          <button type="button" key={f.id || f.nombre} aria-pressed={f.id === elegida} onClick={() => elegir(f.id)} aria-label={`${f.nombre}: ${f.partes.map(x => `${x.nombre} ${x.texto}`).join(', ')}`}>
            <span>{f.total}</span>
            <span className="pila">{f.partes.filter(x => x.valor > 0).toReversed().map(x => <i key={x.nombre} className={x.tono} title={`${x.nombre}: ${x.texto}`} style={{ height: Math.max(2, x.valor / tope * 190) }} />)}</span>
            <span>{f.nombre}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
