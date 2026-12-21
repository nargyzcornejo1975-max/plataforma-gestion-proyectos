// Deriva del Excel todas las cifras del piloto usadas en las maquetas.
import { readWorkbook } from '../scripts/extract_xlsx.mjs';

export function load(path) {
  const T = {};
  for (const s of readWorkbook(path)) for (const t of s.tables) T[t.name.slice(2)] = t.rows;
  const ix = (n, k) => new Map(T[n].map(r => [r[k], r]));
  const E = ['Transformado', 'En proceso', 'Por sustituir', 'Por diagnosticar'];
  const pr = ix('Proyectores', 'proyector_id'), sa = ix('Salas', 'sala_id'), ci = ix('Cines', 'cine_id'), cd = ix('Ciudades', 'ciudad_id'),
    mo = ix('Modelos', 'modelo_id'), fa = ix('Fases', 'fase_id'), ga = ix('Garantias', 'proyector_id'), od = ix('Ordenes', 'alcance_id');
  const iso = n => n == null ? null : new Date((n - 25569) * 864e5).toISOString().slice(0, 10);
  const M = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
  const fecha = n => { const s = iso(n); return s ? `${+s.slice(8)} ${M[+s.slice(5, 7) - 1]} ${s.slice(0, 4)}` : 'sin fecha'; };
  const dg = ix('Diagnosticos', 'proyector_id'), costo = {}, hist = {};
  for (const c of T.Costos) costo[c.orden_id] = (costo[c.orden_id] || 0) + c.estimado_mxn;
  for (const h of T.Fases_hist) (hist[h.orden_id] ??= []).push(h);
  const units = T.Proyecto_activos.map(a => {
    const p = pr.get(a.proyector_id), s = sa.get(p.sala_id), c = ci.get(s.cine_id), y = cd.get(c.ciudad_id), g = ga.get(p.proyector_id), o = od.get(a.alcance_id);
    return {
      id: p.proyector_id, serie: p.serie_demo, modelo: mo.get(p.modelo_id).modelo, sitio: c.nombre.replace('Cine demo ', ''), sitioId: c.cine_id, sala: s.numero_sala,
      ciudad: y.ciudad, pais: a.pais_id, horas: p.horas_operacion, fw: p.firmware_demo, cond: p.condicion, gar: g.estado_corte, garFin: fecha(g.fecha_fin), aut: g.autoriza_intervencion, cob: g.cobertura,
      inst: fecha(p.fecha_instalacion), estado: a.estado, prio: a.prioridad, fase: a.fase_actual_id, faseN: fa.get(a.fase_actual_id).nombre, obj: fecha(a.fecha_objetivo),
      orden: o.orden_id, prog: fecha(o.fecha_programada), instN: p.fecha_instalacion, garN: g.fecha_fin, objN: a.fecha_objetivo, objMes: +iso(a.fecha_objetivo).slice(5, 7),
      motivo: dg.get(p.proyector_id).motivo, est: costo[o.orden_id], hist: (hist[o.orden_id] ?? []).map(h => [fa.get(h.fase_id).nombre, h.estado_fase.toLowerCase(), fecha(h.fecha_evento), h.responsable_rol]),
    };
  });
  const sum = (a, k) => a.reduce((s, r) => s + r[k], 0);
  const cnt = a => E.map(e => a.filter(u => u.estado === e).length);
  const paises = T.Paises.map(p => {
    const u = units.filter(x => x.pais === p.pais_id), c = cnt(u);
    return { id: p.pais_id, n: p.nombre, t: u.length, c, pct: c[0] / u.length, b: T.Presupuestos.find(x => x.pais_id === p.pais_id).presupuesto_mxn, r: sum(T.Costos.filter(x => x.pais_id === p.pais_id), 'real_mxn') };
  });
  const cerradas = T.Ordenes.filter(o => o.fecha_cierre != null), prog = {};
  for (const o of T.Ordenes) if (o.estado_orden === 'Programada') prog[iso(o.fecha_programada)] = (prog[iso(o.fecha_programada)] || 0) + 1;
  const porOrden = new Map(units.map(u => [u.orden, u]));
  const agenda = T.Asignaciones.filter(a => a.estado === 'Programada').map(a => { const u = porOrden.get(a.orden_id); return { tec: a.tecnico_id, dia: +iso(a.fecha_visita).slice(8), orden: u.orden, sitio: u.sitio, pais: u.pais, prio: u.prio }; });
  const hora = x => { const m = Math.round(x * 1440); return String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0'); };
  const asignaciones = T.Asignaciones.map(a => ({ orden: a.orden_id, tecnico: a.tecnico_id, fecha: fecha(a.fecha_visita), inicio: hora(a.hora_inicio), fin: hora(a.hora_fin), estado: a.estado }));
  const q = T.Proyectos[0], proyecto = { id: q.proyecto_id, nombre: q.nombre, moneda: q.moneda_reporte, corte: fecha(q.fecha_corte) };
  return {
    asignaciones, proyecto, agenda, tecnicos: T.Tecnicos.map(t => t.tecnico_id), E, units, paises, total: units.length, c: cnt(units), b: sum(T.Presupuestos, 'presupuesto_mxn'), r: sum(T.Costos, 'real_mxn'),
    meses: M.slice(0, 6).map((m, i) => [m, cerradas.filter(o => +iso(o.fecha_cierre).slice(5, 7) === i + 1).length]),
    prog: Object.keys(prog).sort().map(k => [+k.slice(8), prog[k]]),
    gar: ['Vigente', 'Por vencer', 'Vencida', 'Sin confirmar'].map(g => [g, units.filter(u => u.gar === g).length]),
    fases: T.Fases.map(f => ({ id: f.fase_id, n: f.nombre, flujo: f.flujo, avance: f.avance_al_cerrar, q: units.filter(u => u.fase === f.fase_id).length })),
    stock: T.Inventarios.filter(i => i.disponible <= 3).map(i => ({ p: i.pais_id, a: i.refaccion_id, d: i.disponible })),
    riesgos: T.Riesgos.length, cines: T.Cines.length, tec: T.Tecnicos.length,
    ciudades: T.Ciudades.map(y => ({ n: y.ciudad, p: y.pais_id, lat: y.lat_ref, lon: y.lon_ref, t: units.filter(u => u.ciudad === y.ciudad).length })),
  };
}
