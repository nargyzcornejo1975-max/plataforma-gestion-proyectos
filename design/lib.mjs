// Piezas compartidas: tokens por propuesta, iconos, componentes y escritura de pantallas.
import { writeFileSync, existsSync, readFileSync } from 'node:fs';
import { load } from './data.mjs';

const here = new URL('.', import.meta.url);
if (!process.argv[2]) { console.error('Uso: node design/build.mjs <libro.xlsx>'); process.exit(1); }
export const d = load(process.argv[2]);
export const nf = n => n.toLocaleString('en-US'), pc = x => Math.round(x * 100) + '%', mm = n => (n / 1e6).toFixed(1) + ' M', U = id => d.units.find(u => u.id === id);
const hf = new URL('heights.json', here), H = existsSync(hf) ? JSON.parse(readFileSync(hf)) : {};

const IC = {
  Inicio: 'M3 11l9-7 9 7v9H3z', Proyectos: 'M3 5h7l2 3h9v11H3z', Activos: 'M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9', 'Órdenes': 'M6 3h12v18H6zM9 8h6M9 12h6M9 16h3',
  Personal: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-7 7-7s7 3 7 7M16 3.5a4 4 0 0 1 0 7M18 14.5c2.5 1 4 3.5 4 6.5', Agenda: 'M4 5h16v16H4zM4 10h16M8 3v4M16 3v4', Inventario: 'M4 4h16v5H4zM5 9v11h14V9M10 13h4',
  Costos: 'M4 6h16v13H4zM4 10h16M8 15h4', Riesgos: 'M12 4l9 16H3zM12 10v4M12 17v.5', Reportes: 'M5 20V11M11 20V4M17 20v-7M3 20h18', 'Administración': 'M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4',
  buscar: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM16 16l5 5', mas: 'M12 5v14M5 12h14', ok: 'M5 12l5 5 9-10', aba: 'M5 9l7 7 7-7',
  lugar: 'M12 21s7-7 7-12a7 7 0 0 0-14 0c0 5 7 12 7 12zM12 11a2 2 0 1 0 0-4 2 2 0 0 0 0 4z', foto: 'M3 7h4l2-3h6l2 3h4v13H3zM12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
};
export const ic = (n, s = 18) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${IC[n]}"></path></svg>`;
export const NAV = ['Inicio', 'Proyectos', 'Activos', 'Órdenes', 'Personal', 'Agenda', 'Inventario', 'Costos', 'Riesgos', 'Reportes', 'Administración'];
const file = (p, k) => p === 'A' && k === 'Inicio' ? 'Main' : `${p}-${k.toLowerCase()}`;
export const nav = (p, on, items = NAV, icons = true) => items.map(n => {
  const t = (icons ? ic(n) : '') + `<span>${n}</span>`;
  return ['Inicio', 'Proyectos', 'Activos'].includes(n) ? `<a class="nv${n === on ? ' on' : ''}" href="${file(p, n)}.dc.html"${n === on ? ' aria-current="page"' : ''}>${t}</a>` : `<button type="button" class="nv">${t}</button>`;
}).join('');
export const SK = { Transformado: 1, 'En proceso': 2, 'Por sustituir': 3, 'Por diagnosticar': 4 };
export const st = e => `<span class="st s${SK[e]}"><i></i>${e}</span>`;
export const bar = c => { const t = c.reduce((a, b) => a + b); return `<div class="sb">${c.map((n, i) => `<i class="b${i + 1}" style="width:${(n / t * 100).toFixed(2)}%"></i>`).join('')}</div>`; };
export const leg = `<div class="leg">${d.E.map(st).join('')}</div>`;
export const bt = (t, sec = '', extra = '') => `<button type="button" class="bt ${sec}"${extra ? ` style="${extra}"` : ''}>${t}</button>`;
export const CEN = 'justify-content:center';
export const busca = (id, ph) => `<label class="bus" for="${id}">${ic('buscar', 17)}<input id="${id}" type="text" placeholder="${ph}" aria-label="${ph}"></label>`;
export const nota = `<p class="nota">Maqueta de diseño. Cifras del piloto calculadas desde el Excel ficticio, corte 30 jun 2027. Los otros dos proyectos son ejemplos.</p>`;
export const PROY = [
  ['Modernización de proyectores LATAM', 'Servicio en campo', Math.round(d.c[0] / d.total * 100), nf(d.total) + ' equipos'],
  ['Renovación de terminales de punto de venta', 'Comercio', 18, '420 terminales'],
  ['Implementación de software administrativo', 'Digital, sin activos', 41, '34 actividades'],
];
export const SEL = U('PRJ-MX-00444'), CAMPO = U('PRJ-MX-00050');
export const FILAS = ['PRJ-MX-00009', 'PRJ-MX-00444', 'PRJ-MX-00050', 'PRJ-BR-00965', 'PRJ-MX-00091', 'PRJ-MX-00561', 'PRJ-BR-01096', 'PRJ-MX-00086', 'PRJ-BR-01013', 'PRJ-MX-00097', 'PRJ-MX-00195'].map(U);
export const T8 = d.fases.filter(f => f.flujo === 'Transformar'), S8 = d.fases.filter(f => f.flujo === 'Sustituir');
export const ficha = u => [['Modelo', u.modelo], ['Serie', u.serie], ['Condición', u.cond], ['Firmware', u.fw], ['Horas de operación', nf(u.horas)], ['Instalación', u.inst], ['Garantía', `${u.gar}, ${u.garFin}`], ['Autorización', u.aut]].map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('');
export const pasos = (fs, act) => fs.map((f, i) => `<li class="${i < act ? 'hecho' : i === act ? 'act' : ''}"><b>${i < act ? ic('ok', 13) : i + 1}</b><span>${f.n}</span></li>`).join('');
export const kpis = [
  ['Avance físico', pc(d.c[0] / d.total), `${nf(d.c[0])} de ${nf(d.total)} equipos`],
  ['Gasto al corte', mm(d.r), `${(d.r / d.b * 100).toFixed(1)}% de ${mm(d.b)} MXN eq.`],
  ['Visitas programadas', d.prog.reduce((a, b) => a + b[1], 0), `Del ${d.prog[0][0]} al ${d.prog.at(-1)[0]} de julio`],
  ['Garantías por vencer', d.gar[1][1], 'En los próximos 30 días'],
  ['Existencias bajas', d.stock.length, 'Artículos con 3 o menos'],
];

// Tokens: lo único que cambia de color, letra y forma entre propuestas.
export const P = {
  A: { n: 'A. Consola técnica', font: 'family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@600', fn: ['IBM Plex Sans Condensed', 'IBM Plex Sans'],
    tok: { bg: '#f1f5f5', pa: '#ffffff', ink: '#10272c', mu: '#50666b', li: '#d3dedf', pri: '#0b5563', os: '#083a44', so: '#dcebed', foco: '#e08a1e', s1: '#0b5563', s2: '#55a9b5', s3: '#d9730d', s4: '#b4c0c2', ra: '4px', rb: '2px', rd: '2px', tw: '600', ti: "'IBM Plex Sans Condensed',Arial,sans-serif", tx: "'IBM Plex Sans',Arial,sans-serif" },
    pal: [['pri', 'Petróleo'], ['os', 'Petróleo profundo'], ['s2', 'Agua'], ['s3', 'Ámbar de alerta'], ['s4', 'Gris niebla'], ['bg', 'Fondo']] },
  B: { n: 'B. Informe ejecutivo', font: 'family=Source+Sans+3:wght@400;600&family=Source+Serif+4:wght@400;600', fn: ['Source Serif 4', 'Source Sans 3'],
    tok: { bg: '#ffffff', pa: '#ffffff', ink: '#131c2e', mu: '#566073', li: '#cdd3dd', pri: '#1b3564', os: '#1b3564', so: '#eef1f6', foco: '#b0821a', s1: '#1b3564', s2: '#6f93c9', s3: '#b3372f', s4: '#c5cad3', ra: '0px', rb: '0px', rd: '50%', tw: '400', ti: "'Source Serif 4',Georgia,serif", tx: "'Source Sans 3',Arial,sans-serif" },
    pal: [['pri', 'Azul marino'], ['s2', 'Azul medio'], ['s3', 'Rojo de alerta'], ['s4', 'Gris regla'], ['so', 'Zona de apoyo'], ['bg', 'Blanco']] },
  C: { n: 'C. Centro de operaciones', font: 'family=Inter:wght@400;500;600&family=Space+Grotesk:wght@600', fn: ['Space Grotesk', 'Inter'],
    tok: { bg: '#e6eaf0', pa: '#ffffff', ink: '#0d1420', mu: '#515c6d', li: '#d0d7e1', pri: '#1a49d6', os: '#0e1728', so: '#e5ebfc', foco: '#ff7a1a', s1: '#1a49d6', s2: '#7fb2ff', s3: '#f26a1b', s4: '#b7bfca', ra: '8px', rb: '3px', rd: '3px', tw: '600', ti: "'Space Grotesk',Arial,sans-serif", tx: 'Inter,Arial,sans-serif' },
    pal: [['pri', 'Cobalto'], ['os', 'Noche'], ['s2', 'Celeste'], ['s3', 'Naranja de alerta'], ['s4', 'Acero'], ['bg', 'Fondo']] },
  D: { n: 'D. Espacio modular', font: 'family=Figtree:wght@400;500;600;700', fn: ['Figtree', 'Figtree'],
    tok: { bg: '#f3eef4', pa: '#ffffff', ink: '#2a1630', mu: '#6a5870', li: '#e2d8e5', pri: '#5a2463', os: '#3f1747', so: '#eadff0', foco: '#e5533d', s1: '#5a2463', s2: '#c08ccb', s3: '#e5533d', s4: '#c9bfcc', ra: '22px', rb: '8px', rd: '50%', tw: '700', ti: 'Figtree,Arial,sans-serif', tx: 'Figtree,Arial,sans-serif' },
    pal: [['pri', 'Ciruela'], ['os', 'Ciruela profundo'], ['s2', 'Lila'], ['s3', 'Coral de alerta'], ['s4', 'Gris malva'], ['bg', 'Fondo']] },
};

const BASE = `*{box-sizing:border-box;min-width:0}body{margin:0}h1,h2,h3,p,dl,dd,ol,ul{margin:0;padding:0}ol,ul{list-style:none}a{color:inherit;text-decoration:none}button,input{font:inherit;color:inherit}button{cursor:pointer;background:none;border:0;text-align:left}a:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid var(--foco);outline-offset:2px}
.r{font:15px/1.45 var(--tx);color:var(--ink);background:var(--bg);min-height:100vh;font-variant-numeric:tabular-nums}h1,h2,h3,.num{font-family:var(--ti);line-height:1.12;font-weight:var(--tw)}
.sb{display:flex;gap:2px;height:14px;border-radius:var(--rb);overflow:hidden}.sb i{display:block}.b1{background:var(--s1)}.b2{background:var(--s2)}.b3{background:var(--s3)}.b4{background:var(--s4)}
.st{display:inline-flex;align-items:center;gap:7px;white-space:nowrap}.st i{width:10px;height:10px;border-radius:var(--rd);flex:none}.s1 i{background:var(--s1)}.s2 i{background:var(--s2)}.s3 i{background:var(--s3)}.s4 i{background:var(--s4)}.leg{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13.5px}.nota{font-size:13px;color:var(--mu)}.mu{color:var(--mu)}.sm{font-size:13.5px}
.bt{display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:0 18px;border-radius:var(--ra);background:var(--pri);color:var(--on,#fff);font-weight:600;white-space:nowrap}.bt.sec{background:transparent;color:var(--pri);box-shadow:inset 0 0 0 1.5px var(--pri)}.bus{display:flex;align-items:center;gap:8px;min-height:44px;padding:0 14px;border-radius:var(--ra);background:var(--pa);border:1px solid var(--li);color:var(--mu);flex:1 1 240px}.bus svg{flex:none}.bus input{border:0;background:none;width:100%;min-height:40px}.bus input::placeholder{color:var(--mu);opacity:1}
.t{width:100%;border-collapse:separate;border-spacing:0}.t th,.t td{text-align:left;padding:11px 12px;border-bottom:1px solid var(--li);vertical-align:middle;font-weight:400}.t thead th{font-size:13.5px;color:var(--mu);font-weight:600}.t .n{text-align:right}.t tbody tr:last-child>*{border-bottom:0}.sc{overflow-x:auto}.pg{height:8px;background:var(--li);border-radius:var(--rb);overflow:hidden}.pg i{display:block;height:100%;background:var(--pri)}.fx{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.be{justify-content:space-between}
dt{font-size:13px;color:var(--mu)}dd{font-weight:600}.fi{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 18px}`;

const boards = {};
export function page(name, title, w, css, body, p, x = {}) {
  const h = H[name] ?? x.h ?? 1000, root = Object.entries(x.tok ?? P[p].tok).map(([a, b]) => `--${a}:${b}`).join(';');
  writeFileSync(new URL(`project/${name}.dc.html`, here), `<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>${title}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?${P[p].font}&amp;display=swap">
<style>
${BASE}
${css}
</style>
</helmet>
<div class="r" style="${root}">
${body}
</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{"$preview":{"width":${w},"height":${h}}}'>
class Component extends DCLogic {
renderVals() { return {}; }
}
</script>
</body>
</html>
`);
  boards[name + '.dc.html'] = { w, h, title, ...(x.movil ? {} : { expand: 'fill' }), ...(x.fijo ? {} : { is_interactive: true }) };
}
export function index() {
  const out = {}, notes = {}; let y = 0;
  for (const p of Object.keys(P)) {
    let x = 0, m = 0;
    for (const f of [`${p}-guia`, file(p, 'Inicio'), `${p}-proyectos`, `${p}-activos`, `${p}-movil`, ...(P[p].extra ?? [])]) { const b = boards[f + '.dc.html']; out[f + '.dc.html'] = { x, y, ...b }; x += b.w + 80; m = Math.max(m, b.h); }
    notes['t' + p] = { x: 0, y: y - 240, text: P[p].n, kind: 'title1', maxW: x - 80 };
    y += m + 420;
  }
  const order = ['Main.dc.html', ...Object.keys(out).filter(k => k !== 'Main.dc.html')];
  const cj = new URL('project/canvas.json', here), previo = existsSync(cj) ? JSON.parse(readFileSync(cj)) : {};
  writeFileSync(cj, JSON.stringify({ v: 3, createdOnFiles: previo.createdOnFiles ?? { v: 1, at: new Date().toISOString().slice(0, 19) + 'Z' }, title: 'Trece propuestas de interfaz', launch: { view: 'canvas' }, pages: [], boards: out, order, notes, designSystems: [] }, null, 1));
  console.log(order.length, 'pantallas | cierres por mes', JSON.stringify(d.meses), '| existencias bajas', JSON.stringify(d.stock));
}
