import { useEffect, useRef, useState } from 'react';
import type { Agenda } from '../api';
import { numero } from '../formato';

type Punto = Agenda['puntos'][number] & { visitas: number; pendientes: number };
type Contornos = number[][][];
interface Grupo { x: number; y: number; puntos: Punto[]; visitas: number; pendientes: number }
const RADIO = (n: number) => Math.min(24, 8 + 2.2 * Math.sqrt(n)), BORDE = 46;
/** Lo mínimo que abarca el mapa, en grados. Sin este piso, un solo lugar se acercaba tanto que el mapa quedaba en blanco. */
const ABARCA = 12;

/** Ajusta las coordenadas al recuadro sin deformarlas y junta los puntos que se taparían entre sí. */
function agrupar(puntos: Punto[], ancho: number, alto: number) {
  const lat = puntos.map(p => p.lat), lon = puntos.map(p => p.lon);
  const centro = [(Math.min(...lat) + Math.max(...lat)) / 2, (Math.min(...lon) + Math.max(...lon)) / 2] as const;
  const encoge = Math.cos(centro[0] * Math.PI / 180);  // Un grado de longitud mide menos lejos del ecuador.
  const escala = Math.min((ancho - 2 * BORDE) / (Math.max(Math.max(...lon) - Math.min(...lon), ABARCA) * encoge), (alto - 2 * BORDE) / Math.max(Math.max(...lat) - Math.min(...lat), ABARCA));
  const poner = (lo: number, la: number) => [ancho / 2 + (lo - centro[1]) * encoge * escala, alto / 2 - (la - centro[0]) * escala] as const;
  const grupos: Grupo[] = [];
  for (const p of [...puntos].sort((a, b) => b.visitas - a.visitas)) {
    const [x, y] = poner(p.lon, p.lat);
    const g = grupos.find(g => Math.hypot(g.x - x, g.y - y) < 30);
    if (g) { g.puntos.push(p); g.visitas += p.visitas; g.pendientes += p.pendientes; } else grupos.push({ x, y, puntos: [p], visitas: p.visitas, pendientes: p.pendientes });
  }
  return { grupos, escala, poner };
}

/** ¿Cae el punto dentro del contorno? Cuenta cuántas veces una línea hacia el este cruza el borde: impar es dentro. */
function dentro(c: number[][], lo: number, la: number) {
  let si = false;
  for (let i = 0, j = c.length - 1; i < c.length; j = i++) {
    const [xi, yi] = c[i]!, [xj, yj] = c[j]!;
    if ((yi! > la) !== (yj! > la) && lo < (xj! - xi!) * (la - yi!) / (yj! - yi!) + xi!) si = !si;
  }
  return si;
}

/** Solo los países que caen en el recuadro, cada uno con los lugares que tiene dentro para poder elegirlos de un clic. */
function trazo(paises: Contornos, puntos: Punto[], v: ReturnType<typeof agrupar>, ancho: number, alto: number) {
  return paises.flatMap((c, i) => {
    const q = c.map(([lo, la]) => v.poner(lo!, la!));
    if (!q.some(([x, y]) => x > 0 && y > 0 && x < ancho && y < alto)) return [];
    return [{ i, d: `M${q.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join('L')}Z`, ids: puntos.filter(p => dentro(c, p.lon, p.lat)).map(p => p.id) }];
  });
}

const nombre = (g: Grupo) => {
  if (g.puntos.length === 1) return g.puntos[0]!.nombre;
  const zonas = [...new Set(g.puntos.map(p => p.zona))];
  return zonas.length === 1 ? zonas[0]! : `${zonas[0]} y ${zonas.length - 1} más`;
};

/** Dónde caen las visitas, con las coordenadas guardadas. Los contornos vienen dentro de la plataforma (scripts/contornos.mjs): no sale ningún dato del equipo. */
export function Mapa({ puntos, alElegir }: { puntos: Punto[]; alElegir: (ids: string[]) => void }) {
  const caja = useRef<HTMLDivElement>(null);
  const [ancho, setAncho] = useState(0), [sobre, setSobre] = useState<Grupo | null>(null), [paises, setPaises] = useState<Contornos>([]);
  useEffect(() => { void import('./contornos.json').then(m => setPaises(m.default), () => {}); }, []);  // Sin contornos, el mapa sigue sirviendo.
  useEffect(() => {
    const o = new ResizeObserver(([e]) => setAncho(Math.round(e!.contentRect.width)));
    o.observe(caja.current!);
    return () => o.disconnect();
  }, []);
  useEffect(() => setSobre(null), [puntos]);
  const alto = Math.round(Math.max(300, Math.min(540, ancho * .8))), vista = ancho ? agrupar(puntos, ancho, alto) : null, grupos = vista?.grupos ?? [];
  // Se escribe el nombre de los grupos con más visitas, mientras quepa sin tapar a otro.
  const ocupado = grupos.map(g => { const r = RADIO(g.visitas); return [g.x - r, g.y - r, g.x + r, g.y + r] as const; });
  const rotulos = [...grupos].sort((a, b) => b.visitas - a.visitas).flatMap(g => {
    const largo = nombre(g).length * 7 + 4, r = RADIO(g.visitas);
    for (const [x, y] of [[g.x + r + 5, g.y], [g.x - r - 5 - largo, g.y], [g.x - largo / 2, g.y - r - 12], [g.x - largo / 2, g.y + r + 12]] as const) {
      const c = [x, y - 9, x + largo, y + 9] as const;
      if (c[0] < 2 || c[2] > ancho - 2 || c[1] < 2 || c[3] > alto - 2 || ocupado.some(o => o[0] < c[2] && o[2] > c[0] && o[1] < c[3] && o[3] > c[1])) continue;
      ocupado.push(c);
      return [{ texto: nombre(g), x, y }];
    }
    return [];
  });
  const detalle = (g: Grupo) => `${nombre(g)}: ${numero(g.visitas)} ${g.visitas === 1 ? 'visita' : 'visitas'}, ${numero(g.pendientes)} por hacer`;
  return (
    <div ref={caja} className="mapa-ref" onPointerLeave={() => setSobre(null)}>
      <svg width={ancho} height={alto} role="group" aria-label="Visitas por lugar, en su posición de referencia">
        {/* Un clic en un país con visitas lo elige; con teclado se llega a lo mismo por los círculos, por eso los países no reciben el foco. */}
        {vista && <g className="contornos" aria-hidden="true">{trazo(paises, puntos, vista, ancho, alto).map(c => (
          <path key={c.i} d={c.d} className={c.ids.length ? 'con-lugares' : undefined} onClick={c.ids.length ? () => alElegir(c.ids) : undefined} />
        ))}</g>}
        {grupos.map(g => (
          <g key={g.puntos[0]!.id} role="button" tabIndex={0} aria-label={detalle(g)} className={g.pendientes ? 'con-pendientes' : 'sin-pendientes'}
            onPointerEnter={() => setSobre(g)} onFocus={() => setSobre(g)} onBlur={() => setSobre(null)} onClick={() => alElegir(g.puntos.map(p => p.id))}
            onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); alElegir(g.puntos.map(p => p.id)); } }}>
            <circle cx={g.x} cy={g.y} r={22} fill="transparent" />
            <circle className="burbuja" cx={g.x} cy={g.y} r={RADIO(g.visitas)} />
            <text className="cuenta" x={g.x} y={g.y} textAnchor="middle" dominantBaseline="central">{g.visitas}</text>
          </g>
        ))}
        <g aria-hidden="true" className="rotulos">{rotulos.map(r => <text key={`${r.texto}-${r.x}`} x={r.x} y={r.y} dominantBaseline="central">{r.texto}</text>)}</g>
      </svg>
      {sobre && <div className="globo" aria-hidden="true" style={{ left: Math.min(Math.max(sobre.x, 110), ancho - 110), top: sobre.y, transform: `translate(-50%, ${sobre.y < 90 ? '28px' : 'calc(-100% - 28px)'})` }}>{detalle(sobre)}</div>}
    </div>
  );
}
