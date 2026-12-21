// Reconcilia la API de desarrollo con las filas del libro leídas por separado.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { crearApi } from './api.mjs';
import { load } from '../../design/data.mjs';
import { readWorkbook } from '../../scripts/extract_xlsx.mjs';

const env = new URL('../.env.local', import.meta.url);
const libro = process.env.LIBRO_XLSX ?? (existsSync(env) ? readFileSync(env, 'utf8').match(/^LIBRO_XLSX=(.+)$/m)?.[1].trim() : undefined);
if (!libro) throw new Error('Falta LIBRO_XLSX');
const T = {};
for (const s of readWorkbook(libro)) for (const t of s.tables) T[t.name.slice(2)] = t.rows;
const api = crearApi(load(libro)), pid = T.Proyectos[0].proyecto_id, base = `/projects/${pid}`;
const suma = (a, f) => a.reduce((s, x) => s + f(x), 0), q = o => new URLSearchParams(o);

test('el resumen coincide con las tablas del libro', () => {
  const r = api(base + '/summary'), A = T.Proyecto_activos;
  for (const e of r.estados) assert.equal(e.cantidad, A.filter(a => a.estado === e.nombre).length);
  assert.equal(suma(r.estados, e => e.cantidad), A.length);
  for (const p of r.paises) assert.equal(p.total, A.filter(a => a.pais_id === p.id).length);
  assert.equal(r.presupuesto.asignado, suma(T.Presupuestos, x => x.presupuesto_mxn));
  assert.equal(r.presupuesto.usado, suma(T.Costos, x => x.real_mxn));
  assert.equal(suma(r.visitas.dias, x => x.cantidad), T.Ordenes.filter(o => o.estado_orden === 'Programada').length);
  assert.equal(r.garantiasPorVencer, T.Garantias.filter(g => g.estado_corte === 'Por vencer').length);
});
test('el avance físico es equipos terminados entre total', () => {
  const p = api('/projects').items[0], A = T.Proyecto_activos;
  assert.equal(p.avanceFisico, A.filter(a => a.estado === 'Transformado').length / A.length);
});
test('las fases suman todas las órdenes y la paginación no pierde ninguna', () => {
  const fs = api(base + '/phases').items;
  assert.equal(suma(fs, f => f.cantidad), T.Ordenes.length);
  for (const f of fs) {
    const n = api(base + '/orders', q({ fase: f.id })).paginas, ids = new Set();
    for (let i = 1; i <= n; i++) for (const o of api(base + '/orders', q({ fase: f.id, pagina: i })).items) ids.add(o.id);
    assert.equal(ids.size, f.cantidad);
  }
});
test('las columnas cuadran en cada nivel', () => {
  const c = api(base + '/locations').columnas;
  assert.equal(suma(c[0].items, x => x.cantidad), T.Proyecto_activos.length);
  for (let i = 1; i < c.length; i++) assert.equal(suma(c[i].items, x => x.cantidad), c[i - 1].items.find(x => x.seleccionado).cantidad);
});
test('filtrar, buscar y abrir un nodo', () => {
  const uno = T.Proyectores.at(-1);
  const b = api(base + '/locations', q({ q: uno.serie_demo }));
  assert.equal(b.total, 1); assert.equal(b.activo, uno.proyector_id);
  assert.equal(api(base + '/locations', q({ nodo: uno.proyector_id })).activo, uno.proyector_id);
  const e = api(base + '/locations', q({ estado: 'Por sustituir' }));
  assert.equal(e.total, T.Proyecto_activos.filter(a => a.estado === 'Por sustituir').length);
  const nada = api(base + '/locations', q({ q: 'no-existe' }));
  assert.equal(nada.total, 0); assert.equal(nada.activo, null); assert.deepEqual(nada.columnas, []);
});
test('una orden usa su asignación real y los objetos ajenos no existen', () => {
  const a = T.Asignaciones[0], o = api(`${base}/orders/${a.orden_id}`);
  assert.equal(o.campos.find(c => c.etiqueta === 'Técnico').valor, a.tecnico_id);
  assert.equal(api(`${base}/orders/OT-99999`), null);
  assert.equal(api('/projects/OTRO/summary'), null);
});
test('vigencia, cobertura y autorización llegan separadas y sin corregir', () => {
  for (const g of T.Garantias) {
    const r = api(base + '/assets/' + g.proyector_id).garantia;
    assert.deepEqual([r.vigencia, r.cobertura, r.autorizacion], [g.estado_corte, g.cobertura ?? null, g.autoriza_intervencion]);
  }
});
test('pedir una orden devuelve su fase y la página que la contiene', () => {
  for (const o of T.Ordenes.filter((_, i) => i % 50 === 0)) {
    const r = api(base + '/orders', q({ orden: o.orden_id }));
    assert.equal(r.fase, o.fase_actual_id);
    assert.ok(r.items.some(x => x.id === o.orden_id));
  }
});
