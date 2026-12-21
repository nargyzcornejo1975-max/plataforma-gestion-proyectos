// Solo para pruebas: calcula desde el Excel lo que debe responder la API real (ver backend/tests/test_contrato.py).
// Traduce los datos del piloto a un contrato genérico: ubicaciones, activos, fases y órdenes.
// El vocabulario del sector (sala, tipo de equipo) viaja como dato, nunca como código de la interfaz.
const TONO = { Transformado: 'hecho', 'En proceso': 'curso', 'Por sustituir': 'alerta', 'Por diagnosticar': 'pendiente' };
const MODULOS = ['proyectos', 'activos', 'ordenes', 'agenda', 'inventario', 'costos', 'reportes', 'personal', 'riesgos', 'administracion'];
const NIVELES = ['País', 'Ciudad', 'Sitio', 'Sala'];
const TAM = 12;

export function crearApi(d) {
  const P = d.proyecto, contar = us => d.E.map(e => ({ nombre: e, tono: TONO[e], cantidad: us.filter(u => u.estado === e).length }));
  const estado = u => ({ nombre: u.estado, tono: TONO[u.estado] });
  const pais = new Map(d.paises.map(p => [p.id, p.n]));
  const asig = new Map(d.asignaciones.map(a => [a.orden, a]));
  // Ruta de cada activo en el árbol de ubicaciones; el último nivel es el propio activo.
  const ruta = u => [[u.pais, pais.get(u.pais)], [`${u.pais}/${u.ciudad}`, u.ciudad], [`${u.pais}/${u.ciudad}/${u.sitioId}`, 'Sitio ' + u.sitioId.slice(-3)], [u.id, `Sala ${u.sala}`]];
  const arbol = d.units.map(u => ({ u, r: ruta(u) }));

  const fasesDe = u => {
    const fs = d.fases.filter(f => f.flujo === d.fases.find(x => x.id === u.fase).flujo), act = fs.findIndex(f => f.id === u.fase);
    const cerrada = u.estado === 'Transformado';
    return { actual: u.faseN, numero: act + 1, pasos: fs.map((f, i) => ({ nombre: f.n, estado: i < act || cerrada ? 'hecho' : i === act ? 'actual' : 'pendiente' })) };
  };
  // Solo cuentan las fases cerradas: un equipo terminado vale 1; los demás, lo acumulado hasta la fase anterior.
  const peso = u => {
    if (u.estado === 'Transformado') return 1;
    const fs = d.fases.filter(f => f.flujo === d.fases.find(x => x.id === u.fase).flujo), i = fs.findIndex(f => f.id === u.fase);
    return i ? fs[i - 1].avance : 0;
  };
  const ponderado = us => us.length ? us.reduce((s, u) => s + peso(u), 0) / us.length : null;
  const proyecto = () => ({
    id: P.id, nombre: P.nombre, sector: 'Servicio en campo', modulos: MODULOS, corte: P.corte, origen: 'Datos ficticios del piloto, importados del Excel.',
    total: d.total, unidad: 'equipos', avanceFisico: d.total ? d.c[0] / d.total : null,
  });
  const resumen = () => ({
    avancePonderado: ponderado(d.units),
    estados: contar(d.units),
    nivel: NIVELES[0],
    paises: d.paises.map(p => ({ id: p.id, nombre: p.n, total: p.t, avanceFisico: p.t ? p.c[0] / p.t : null, avancePonderado: ponderado(d.units.filter(u => u.pais === p.id)), estados: contar(d.units.filter(u => u.pais === p.id)) })),
    presupuesto: { asignado: d.b, usado: d.r, moneda: P.moneda },
    visitas: { periodo: 'julio', dias: d.prog.map(([dia, cantidad]) => ({ dia, cantidad })) },
    porAprobar: { cantidad: d.fases.find(f => f.id === 'S02').q, titulo: 'Sustituciones por aprobar', detalle: 'Esperan a coordinación técnica.', fase: 'S02' },
    garantiasPorVencer: d.gar.find(g => g[0] === 'Por vencer')[1],
    existenciasBajas: d.stock.length,
    riesgos: d.riesgos,
    umbrales: { diasPorVencer: 30, existenciaMinima: 3 },
  });
  const explorar = q => {
    const filtro = q.get('estado'), texto = (q.get('q') ?? '').trim().toLowerCase();
    const visibles = arbol.filter(({ u }) => (!filtro || u.estado === filtro) && (!texto || [u.id, u.serie, u.sitio, u.sitioId, u.orden].some(x => x.toLowerCase().includes(texto))));
    const nodo = q.get('nodo') ?? '';
    const meta = visibles.find(x => x.r.some(([id]) => id === nodo)) ?? visibles[0];
    // Dentro del nodo pedido se elige el primer hijo en cada nivel, así la ficha siempre está completa.
    const columnas = NIVELES.map((nombre, n) => {
      const items = new Map();
      for (const x of visibles) {
        if (n && x.r[n - 1][0] !== meta.r[n - 1][0]) continue;
        const [id, t] = x.r[n], previo = items.get(id);
        if (previo) previo.cantidad++;
        else items.set(id, { id, nombre: t, cantidad: 1, ...(n === NIVELES.length - 1 ? { estado: estado(x.u) } : {}), seleccionado: id === meta.r[n][0] });
      }
      return { nombre, items: [...items.values()] };
    });
    return { total: visibles.length, estados: d.E, columnas: meta ? columnas : [], ruta: meta ? meta.r.map(([id, nombre]) => ({ id, nombre })) : [], activo: meta?.u.id ?? null };
  };
  const activo = id => {
    const x = arbol.find(({ u }) => u.id === id); if (!x) return null;
    const { u } = x;
    return {
      id: u.id, tipo: 'Proyector cinematográfico', estado: estado(u), fases: fasesDe(u), orden: u.orden, objetivo: u.obj,
      campos: [['Modelo', u.modelo], ['Serie', u.serie], ['Condición', u.cond], ['Firmware', u.fw], ['Horas de operación', u.horas], ['Instalación', u.inst], ['Sitio', u.sitio], ['Motivo del diagnóstico', u.motivo]].map(([etiqueta, valor]) => ({ etiqueta, valor })),
      // Tres datos distintos: la vigencia no implica cobertura ni autorización.
      garantia: { vigencia: u.gar, vence: u.garN == null ? null : u.garFin, cobertura: u.cob ?? null, autorizacion: u.aut },
    };
  };
  const ordenes = q => {
    const pedida = d.units.find(u => u.orden === q.get('orden')), fase = pedida?.fase ?? q.get('fase');
    const us = d.units.filter(u => !fase || u.fase === fase);
    const pag = pedida ? Math.floor(us.indexOf(pedida) / TAM) + 1 : Math.max(1, Number.parseInt(q.get('pagina') ?? '1', 10) || 1);
    const paginas = Math.max(1, Math.ceil(us.length / TAM)), p = Math.min(pag, paginas);
    return { total: us.length, pagina: p, paginas, fase, items: us.slice((p - 1) * TAM, p * TAM).map(u => ({ id: u.orden, lugar: u.sitio })) };
  };
  const orden = id => {
    const u = d.units.find(x => x.orden === id); if (!u) return null;
    const a = asig.get(id);
    return {
      id, lugar: `${u.sitio}, sala ${u.sala}`, estado: estado(u), prioridad: u.prio, fases: fasesDe(u), activo: u.id,
      campos: [['Visita', a ? a.fecha : 'Sin programar'], ['Horario', a ? `${a.inicio} a ${a.fin}` : 'Sin programar'], ['Técnico', a ? a.tecnico : 'Sin asignar'], ['Modelo', u.modelo], ['Objetivo', u.obj], ['Garantía', u.gar], ['Condición', u.cond], ['Costo estimado', u.est ?? null], ['Moneda', P.moneda]].map(([etiqueta, valor]) => ({ etiqueta, valor })),
      historial: u.hist.map(([fase, est, fecha, por]) => ({ fase, estado: est, fecha, por, motivo: null })),
    };
  };

  return (ruta, q = new URLSearchParams()) => {
    if (ruta === '/projects') return { items: [proyecto()] };
    const m = ruta.match(/^\/projects\/([^/]+)\/(summary|phases|orders|assets|locations)(?:\/([^/]+))?$/);
    if (!m || m[1] !== P.id) return null;
    const [, , recurso, id] = m;
    if (id) return recurso === 'orders' ? orden(id) : recurso === 'assets' ? activo(id) : null;
    if (recurso === 'summary') return resumen();
    if (recurso === 'phases') return { items: d.fases.map(f => ({ id: f.id, nombre: f.n, flujo: f.flujo, cantidad: f.q })) };
    if (recurso === 'orders') return ordenes(q);
    if (recurso === 'locations') return explorar(q);
    return null;
  };
}
