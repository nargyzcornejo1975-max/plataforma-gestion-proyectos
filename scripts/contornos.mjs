// Convierte los contornos de países de Natural Earth (dominio público) en la lista de líneas que dibuja el mapa.
// Origen: https://cdn.jsdelivr.net/npm/world-atlas@2.0.2/countries-110m.json. Uso: node scripts/contornos.mjs <countries-110m.json>
import { readFileSync, writeFileSync } from 'node:fs';
const t = JSON.parse(readFileSync(process.argv[2], 'utf8')), { scale: [ex, ey], translate: [tx, ty] } = t.transform;
// TopoJSON guarda cada punto como diferencia con el anterior.
const arcos = t.arcs.map(a => { let x = 0, y = 0; return a.map(([dx, dy]) => [(x += dx) * ex + tx, (y += dy) * ey + ty]); });
const anillo = ids => ids.flatMap((i, k) => { const a = i < 0 ? arcos[~i].toReversed() : arcos[i]; return k ? a.slice(1) : a; });
const paises = t.objects.countries.geometries.flatMap(g => (g.type === 'Polygon' ? [g.arcs] : g.arcs ?? []).flatMap(p => p.map(r => anillo(r).map(([x, y]) => [+x.toFixed(1), +y.toFixed(1)]))));
writeFileSync(new URL('../frontend/src/components/contornos.json', import.meta.url), JSON.stringify(paises));
console.log(`${paises.length} contornos`);
