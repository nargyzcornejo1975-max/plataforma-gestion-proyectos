// Auditoría independiente del libro piloto. Uso: node scripts/audit_xlsx.mjs <libro.xlsx>
import { readWorkbook } from './extract_xlsx.mjs';
const wb = readWorkbook(process.argv[2]);
const T = {}; for (const s of wb) for (const t of s.tables) T[t.name.replace(/^T_/, '')] = t;
const R = n => T[n].rows, ix = (n, k) => new Map(R(n).map(r => [r[k], r]));
const out = []; const chk = (n, bad, note = '') => out.push([bad.length ? 'REVISAR' : 'OK', n, bad.length, note, bad.slice(0, 2).map(b => JSON.stringify(b)).join(' ').slice(0, 260)]);
const D = R('Diccionario'), names = [...new Set(D.map(d => d.tabla))];
let pk = 0, fk = 0;
for (const n of names) {
  const ds = D.filter(d => d.tabla === n), cols = new Set(T[n].cols);
  chk(`Diccionario = columnas: ${n}`, [...ds.filter(d => !cols.has(d.campo)).map(d => d.campo), ...T[n].cols.filter(c => !ds.some(d => d.campo === c))]);
  for (const d of ds) {
    if (d.clave === 'PK') { pk++; const v = R(n).map(r => r[d.campo]); chk(`PK ${n}.${d.campo}`, v.filter((x, i) => x == null || v.indexOf(x) !== i)); }
    if (d.referencia) { fk++; const [a, b] = d.referencia.split('.'), m = ix(a, b); chk(`FK ${n}.${d.campo} -> ${d.referencia}`, R(n).filter(r => r[d.campo] != null && !m.has(r[d.campo])), `nulos ${R(n).filter(r => r[d.campo] == null).length}`); }
  }
}
const proy = ix('Proyectores', 'proyector_id'), sala = ix('Salas', 'sala_id'), cine = ix('Cines', 'cine_id'), ciu = ix('Ciudades', 'ciudad_id'), alc = ix('Proyecto_activos', 'alcance_id'),
  ord = ix('Ordenes', 'orden_id'), tec = ix('Tecnicos', 'tecnico_id'), diag = ix('Diagnosticos', 'diagnostico_id'), gar = ix('Garantias', 'proyector_id'), mod = ix('Modelos', 'modelo_id'), reg = ix('Compatibilidad', 'regla_id'), rut = ix('Rutas', 'ruta_id'), fase = ix('Fases', 'fase_id'), ref = ix('Refacciones', 'refaccion_id');
const cineDe = a => cine.get(sala.get(proy.get(a.proyector_id).sala_id).cine_id), paisDe = a => ciu.get(cineDe(a).ciudad_id).pais_id;
const corte = R('Proyectos')[0].fecha_corte, ob = o => alc.get(o.alcance_id), sum = (a, k) => a.reduce((s, r) => s + (r[k] || 0), 0);
const dup = (a, k) => { const c = {}; a.forEach(r => (c[k(r)] ??= []).push(r)); return Object.entries(c).filter(e => e[1].length > 1).map(([x, v]) => ({ clave: x, n: v.length })); };
chk('Serie única', dup(R('Proyectores'), r => r.serie_demo));
chk('Proyecto+activo único', dup(R('Proyecto_activos'), r => r.proyecto_id + r.proyector_id));
chk('País del alcance = país geográfico', R('Proyecto_activos').filter(a => paisDe(a) !== a.pais_id));
chk('Regla del diagnóstico corresponde al modelo', R('Diagnosticos').filter(d => reg.get(d.regla_id).modelo_id !== proy.get(d.proyector_id).modelo_id));
chk('Decisión Transformar en modelo no compatible', R('Diagnosticos').filter(d => d.decision === 'Transformar' && reg.get(d.regla_id).resultado_demo !== 'Compatible'));
chk('Transformar con firmware menor al mínimo', R('Diagnosticos').filter(d => d.decision === 'Transformar' && parseFloat(proy.get(d.proyector_id).firmware_demo) < parseFloat(reg.get(d.regla_id).firmware_min_demo)));
chk('Transformar con condición Mala o Sin revisión', R('Diagnosticos').filter(d => d.decision === 'Transformar' && /Mala|Sin/.test(proy.get(d.proyector_id).condicion)));
chk('Orden y diagnóstico apuntan al mismo equipo', R('Ordenes').filter(o => diag.get(o.diagnostico_id).proyector_id !== ob(o).proyector_id));
chk('Fase actual orden = fase alcance', R('Ordenes').filter(o => o.fase_actual_id !== ob(o).fase_actual_id));
const gEst = g => g.fecha_fin == null ? 'Sin confirmar' : g.fecha_fin < corte ? 'Vencida' : g.fecha_fin <= corte + 30 ? 'Por vencer' : 'Vigente';
chk('Estado de garantía = regla RN-03 al corte', R('Garantias').filter(g => gEst(g) !== g.estado_corte));
chk('Garantía vencida o sin confirmar con autorización Sí', R('Garantias').filter(g => /Vencida|Sin/.test(g.estado_corte) && /^Sí/.test(g.autoriza_intervencion)));
chk('Cierre anterior a apertura', R('Ordenes').filter(o => o.fecha_cierre != null && o.fecha_cierre < o.fecha_apertura));
chk('Cierre posterior al corte', R('Ordenes').filter(o => o.fecha_cierre > corte));
chk('Orden programada antes o en el corte sin cerrar', R('Ordenes').filter(o => o.estado_orden === 'Programada' && o.fecha_programada <= corte));
chk('Cierre posterior a fecha objetivo', R('Ordenes').filter(o => o.fecha_cierre > ob(o).fecha_objetivo));
chk('Abierta con fecha objetivo vencida al corte', R('Ordenes').filter(o => o.estado_orden !== 'Cerrada' && ob(o).fecha_objetivo < corte));
chk('Evidencia de cierre existe y es de la misma orden', R('Ordenes').filter(o => o.evidencia_cierre && !R('Evidencias').some(e => e.evidencia_id === o.evidencia_cierre && e.orden_id === o.orden_id)));
chk('Cerrada con garantía que no autoriza (Pendiente)', R('Ordenes').filter(o => o.estado_orden === 'Cerrada' && gar.get(ob(o).proyector_id).autoriza_intervencion === 'Pendiente'));
chk('Solape técnico/fecha/hora', dup(R('Asignaciones'), a => a.tecnico_id + '|' + a.fecha_visita));
chk('Técnico de otro país', R('Asignaciones').filter(a => tec.get(a.tecnico_id).pais_id !== ob(ord.get(a.orden_id)).pais_id));
chk('Asignación: fecha = orden', R('Asignaciones').filter(a => a.fecha_visita !== ord.get(a.orden_id).fecha_programada));
chk('Visitas en sábado o domingo', R('Asignaciones').filter(a => { const d = new Date((a.fecha_visita - 25569) * 864e5).getUTCDay(); return d === 0 || d === 6; }));
chk('Ciudad de ruta = ciudad del cine', R('Paradas_ruta').filter(p => cine.get(p.cine_id).ciudad_id !== rut.get(p.ruta_id).ciudad_id));
chk('Cine de parada = cine de la orden', R('Paradas_ruta').filter(p => cineDe(ob(ord.get(p.orden_id))).cine_id !== p.cine_id));
chk('Stock: disponible = físico - reservado >= 0', R('Inventarios').filter(i => i.stock_fisico - i.reservado !== i.disponible || i.disponible < 0));
const need = {}; R('Ordenes').filter(o => o.tipo === 'Transformar' && o.estado_orden !== 'Cerrada').forEach(o => { const k = ob(o).pais_id + '/' + mod.get(proy.get(ob(o).proyector_id).modelo_id).kit_id; need[k] = (need[k] || 0) + 1; });
chk('Kits: en proceso vs reservado', Object.entries(need).map(([k, n]) => { const i = R('Inventarios').find(x => x.pais_id + '/' + x.refaccion_id === k); return { k, requeridos: n, reservado: i?.reservado, fisico: i?.stock_fisico }; }).filter(x => x.requeridos !== x.reservado));
const sus = {}; R('Ordenes').filter(o => o.tipo === 'Sustituir').forEach(o => sus[ob(o).pais_id] = (sus[ob(o).pais_id] || 0) + 1);
chk('Equipos de sustitución: requeridos vs stock físico', Object.entries(sus).map(([p, n]) => { const i = R('Inventarios').find(x => x.pais_id === p && x.refaccion_id === 'EQ-01'); return { p, requeridos: n, fisico: i.stock_fisico, reservado: i.reservado }; }).filter(x => x.fisico < x.requeridos));
const hist = {}; R('Fases_hist').forEach(h => (hist[h.orden_id] ??= []).push(h));
chk('Órdenes sin historial', R('Ordenes').filter(o => !hist[o.orden_id]));
chk('Historial en flujo distinto al tipo', R('Fases_hist').filter(h => fase.get(h.fase_id).flujo !== ord.get(h.orden_id).tipo));
chk('Historial: fechas retroceden respecto a la secuencia', Object.entries(hist).filter(([, h]) => { const s = [...h].sort((a, b) => fase.get(a.fase_id).secuencia - fase.get(b.fase_id).secuencia); return s.some((x, i) => i && x.fecha_evento < s[i - 1].fecha_evento); }).map(([o]) => o));
chk('Historial: fases faltantes antes de la actual', R('Ordenes').filter(o => (hist[o.orden_id] || []).length !== fase.get(o.fase_actual_id).secuencia));
chk('Evento de historial posterior al corte', R('Fases_hist').filter(h => h.fecha_evento > corte));
chk('Fase completada previa a apertura', R('Fases_hist').filter(h => h.fecha_evento < ord.get(h.orden_id).fecha_apertura));
chk('Sustitución (S02 o más) con aprobación pendiente', R('Ordenes').filter(o => o.tipo === 'Sustituir' && diag.get(o.diagnostico_id).aprobacion === 'Pendiente'));
chk('Costo real en orden no cerrada', R('Costos').filter(c => c.real_mxn > 0 && ord.get(c.orden_id).estado_orden !== 'Cerrada'));
chk('Costos: país = país del alcance', R('Costos').filter(c => c.pais_id !== ob(ord.get(c.orden_id)).pais_id));
chk('Certificación vencida al visitar', R('Asignaciones').filter(a => !R('Certificaciones').some(c => c.tecnico_id === a.tecnico_id && c.vigencia_hasta >= a.fecha_visita)));
const g = (a, k) => a.reduce((m, r) => (m[k(r)] = (m[k(r)] || 0) + 1, m), {});
if (!process.argv.includes('--kpi')) { for (const r of out) if (r[0] !== 'OK' || !/^(PK|FK|Dicc)/.test(r[1])) console.log(r.join(' | ')); console.log(`\nComprobaciones: ${out.length}; OK ${out.filter(r => r[0] === 'OK').length}; PK ${pk}; FK ${fk}`); }
const cost = R('Costos');
console.log(JSON.stringify({ tablas: names.map(n => n + ':' + R(n).length).join(' '), dominio: names.length, presupuesto: sum(R('Presupuestos'), 'presupuesto_mxn'), real: sum(cost, 'real_mxn'), estimado: sum(cost, 'estimado_mxn'),
  concepto: ['Materiales', 'Mano de obra', 'Logística'].map(c => [c, sum(cost.filter(x => x.concepto === c), 'estimado_mxn'), sum(cost.filter(x => x.concepto === c), 'real_mxn')]),
  estadoPais: g(R('Proyecto_activos'), a => a.pais_id + '/' + a.estado), fases: g(R('Ordenes'), o => o.fase_actual_id), garantiaPais: g(R('Garantias'), x => proy.get(x.proyector_id).proyector_id.slice(4, 6) + '/' + x.estado_corte),
  cierresMes: g(R('Ordenes').filter(o => o.fecha_cierre), o => new Date((o.fecha_cierre - 25569) * 864e5).toISOString().slice(0, 7)), progMes: g(R('Ordenes').filter(o => o.estado_orden === 'Programada'), o => new Date((o.fecha_programada - 25569) * 864e5).toISOString().slice(0, 10)),
  prioridadAbiertas: g(R('Ordenes').filter(o => o.estado_orden !== 'Cerrada'), o => ob(o).prioridad), porModelo: g(R('Proyectores'), p => p.modelo_id) }, null, 1));
console.log(JSON.stringify([R('Modelos'), R('Refacciones'), R('Compatibilidad'), R('Ciudades').map(c => [c.ciudad_id, c.ciudad, c.lat_ref, c.lon_ref, R('Proyecto_activos').filter(a => cineDe(a).ciudad_id === c.ciudad_id).length, R('Proyecto_activos').filter(a => cineDe(a).ciudad_id === c.ciudad_id && a.estado === 'Transformado').length]), R('Fases').map(f => f.fase_id + ' ' + f.nombre)]));
console.log(JSON.stringify(['Transformado', 'En proceso', 'Por sustituir', 'Por diagnosticar'].flatMap(e => R('Proyecto_activos').filter(a => a.estado === e && ['MX', 'BR', 'CL'].includes(a.pais_id)).filter((a, i) => i % 61 === 7).slice(0, 3).map(a => { const p = proy.get(a.proyector_id), c = cineDe(a); return [p.proyector_id, p.serie_demo, mod.get(p.modelo_id).fabricante_demo + ' ' + mod.get(p.modelo_id).modelo, mod.get(p.modelo_id).tecnologia_origen, c.nombre, sala.get(p.sala_id).numero_sala, p.horas_operacion, p.firmware_demo, p.condicion, gar.get(p.proyector_id).estado_corte, gar.get(p.proyector_id).autoriza_intervencion, e, a.prioridad, a.fase_actual_id, a.fecha_objetivo, p.fecha_instalacion, gar.get(p.proyector_id).fecha_fin]; }))));
