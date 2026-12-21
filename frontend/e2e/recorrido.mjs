// Recorre la interfaz como lo haría una persona, contra la API y PostgreSQL reales. Solo usa la base de pruebas.
// Uso, en frontend/: npm run test:e2e. Necesita PostgreSQL en marcha; levanta su propia API y su propia interfaz.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, before, test } from 'node:test';
import { createServer } from 'vite';
import { abrirNavegador } from './navegador.mjs';

const API = 8010, WEB = 5180, origen = `http://127.0.0.1:${WEB}`;
const python = process.env.PYTHON ?? join(homedir(), '.venvs/project-operations', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const carpeta = mkdtempSync(join(tmpdir(), 'evidencia-')), imagen = join(carpeta, 'prueba.png');
writeFileSync(imagen, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64'));
let api, web, navegador, datos, orden;
const gente = {};

before(async () => {
  api = spawn(python, ['-X', 'utf8', 'tests/servidor_e2e.py', String(API)], { cwd: join(import.meta.dirname, '../../backend'), env: { ...process.env, PYTHONPATH: '.' } });
  datos = await new Promise((bien, mal) => {
    let salida = '', error = '';
    api.stdout.on('data', d => { salida += d; const m = /^DATOS (.+)$/m.exec(salida); if (m) bien(JSON.parse(m[1])); });
    api.stderr.on('data', d => { error += d; });
    api.on('exit', () => mal(new Error(`La API de pruebas no arrancó.\n${error.slice(-1500)}`)));
  });
  for (let i = 0; !(await fetch(`http://127.0.0.1:${API}/ready`).then(r => r.ok, () => false)); i++) { assert.ok(i < 100, 'La API no respondió.'); await new Promise(r => setTimeout(r, 100)); }
  process.env.API_URL = `http://127.0.0.1:${API}`;
  web = await createServer({ root: join(import.meta.dirname, '..'), configFile: join(import.meta.dirname, '../vite.config.js'), server: { port: WEB, hmr: false, watch: null }, cacheDir: join(carpeta, 'vite'), logLevel: 'error' });
  await web.listen();
  navegador = await abrirNavegador();
});
after(async () => {
  await navegador?.cerrar();
  await web?.close();
  api?.kill();
  rmSync(carpeta, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
});

async function entrar(nombre, ancho, alto) {
  const p = gente[nombre] = await navegador.persona(origen, ancho, alto);
  await p.ir('/');
  await p.escribir('Correo', datos.correos[nombre]);
  await p.escribir('Contraseña', datos.clave);
  await p.pulsar('Entrar');
  return p;
}
const ruta = r => `/p/${datos.proyecto}${r}`;
const caso = (nombre, fn) => test(nombre, async () => {
  await fn();
  for (const [quien, p] of Object.entries(gente)) assert.deepEqual(p.errores, [], `Errores en la pantalla de ${quien}`);
});

caso('una contraseña equivocada no entra', async () => {
  const p = await navegador.persona(origen);
  await p.ir('/');
  await p.escribir('Correo', datos.correos.Opera);
  await p.escribir('Contraseña', 'no-es-esta-clave');
  await p.pulsar('Entrar');
  await p.ver('no coinciden');
});

caso('crear una orden y llevarla hasta las pruebas, desde un teléfono', async () => {
  const p = await entrar('Opera', 390, 844), c = await entrar('Coordina');
  await p.ver('Recorrido');
  await p.ir(ruta('/ordenes/nueva'));
  await p.escribir('Título', 'Publicar el recorrido');
  await p.escribir('Flujo de trabajo', 'Función nueva');
  await p.escribir('Área', 'Interfaz');
  await p.escribir('Criterio de aceptación', 'Se ve completo');
  await p.escribir('Motivo', 'Empieza el trabajo');
  await p.pulsar('Crear orden');
  await p.ver('Mover de fase');
  orden = decodeURIComponent((await p.evaluar(() => location.pathname)).split('/').pop());
  for (const fase of ['Desarrollo', 'Revisión']) {
    await p.escribir('Motivo del cambio', 'Listo');
    await p.pulsar(`Pasar a ${fase}`);
    await p.ver(`La orden pasó a ${fase}.`);
  }
  await p.ver('Todavía no puede pasar a Preparar publicación.');  // Falta autorizar, y Operación no puede hacerlo.
  assert.equal(await p.evaluar(() => document.body.innerText.includes('Autorizar la intervención')), false);

  await c.ir(ruta(`/ordenes/${orden}`));
  await c.pulsar('Autorizar la intervención');
  await c.escribir('Documento o referencia', 'ACTA-1');
  await c.escribir('Motivo', 'Revisado', 'Documento o referencia');
  await c.pulsar('Autorizar');
  await c.ver('Intervención autorizada.');

  await p.ir(ruta(`/ordenes/${orden}`));
  await p.escribir('Motivo del cambio', 'Autorizada');
  await p.pulsar('Pasar a Preparar publicación');
  await p.ver('La orden pasó a Preparar publicación.');
});

caso('registrar evidencia y pruebas, y que cierre otra persona', async () => {
  const p = gente.Opera, c = gente.Coordina;
  await p.pulsar('Agregar evidencia');
  await p.archivo('Archivo', imagen);
  await p.escribir('Qué muestra', 'La pantalla final');
  await p.pulsar('Guardar evidencia');
  await p.ver('Descargar prueba.png');
  for (const prueba of ['Pruebas automáticas', 'Revisión de otra persona']) {
    await p.pulsar('Registrar resultado', prueba);
    await p.pulsar('Pasó', prueba);
    await p.ver(`${prueba}: pasó.`);
  }
  await p.ver('debe cerrarla otra persona');
  await c.ir(ruta(`/ordenes/${orden}`));
  await c.ver('Cerrar la orden');
  await c.escribir('Comentario de aceptación', 'Todo en orden');
  await c.pulsar('Cerrar orden');
  await c.ver('Orden cerrada.');
  await c.ir(ruta(''));
  await c.ver('100%');
});

caso('registrar, corregir y anular un costo', async () => {
  const c = gente.Coordina;
  await c.ir(ruta('/costos'));
  await c.ver('Todavía no hay costos registrados.');
  await c.pulsar('Fijar el presupuesto');
  await c.escribir('Presupuesto', '1000');
  await c.escribir('Motivo', 'Aprobado');
  await c.pulsar('Guardar presupuesto');
  await c.ver('Presupuesto guardado.');
  await c.pulsar('Registrar un costo');
  await c.escribir('Concepto', 'Licencias', 'Importe previsto');
  await c.escribir('Importe previsto', '300');
  await c.escribir('Orden', 'NO-EXISTE');
  await c.pulsar('Registrar costo');
  await c.ver('No existe una orden con esa clave en este proyecto.');
  await c.escribir('Orden', orden);
  await c.pulsar('Registrar costo');
  await c.ver('Costo registrado.');
  await c.ver('Sin importe real');
  await c.ver('0.0%');  // Previsto no es gastado.
  await c.pulsar('Registrar importe real o anular');
  await c.escribir('Importe real', '1250', 'Guardar importe');
  await c.escribir('Motivo', 'Factura', 'Guardar importe');
  await c.pulsar('Guardar importe');
  await c.ver('125.0%');
  await c.ver('Excedido 250');
  await c.escribir('Motivo', 'Duplicado', 'Anular costo');
  await c.pulsar('Anular costo');
  await c.ver('Anulado, no suma. Duplicado');
  await c.ver('0.0%');
});

caso('registrar un riesgo, filtrarlo en la matriz y cerrarlo', async () => {
  const p = gente.Opera;
  await p.ir(ruta('/riesgos'));
  await p.pulsar('Registrar un riesgo');
  for (const [campo, valor] of [['Qué puede pasar', 'Se retrasa la revisión'], ['Probabilidad', 'Alta'], ['Impacto', 'Medio'], ['Qué se hará para evitarlo', 'Reservar a quien revisa'], ['Responsable', 'Calidad']]) await p.escribir(campo, valor);
  await p.pulsar('Registrar riesgo');
  await p.ver('Riesgo registrado.');
  await p.ver('Nivel alto');
  await p.pulsar('1 con probabilidad alta e impacto medio. Nivel alto');
  await p.ver('Ver todos los niveles');
  await p.pulsar('Cambiar estado');
  await p.escribir('Motivo', 'Ya se revisó', 'Poner en atención');
  await p.pulsar('Cerrar');
  await p.ver('El riesgo quedó en «Cerrado».');
  await p.noEsta('Se retrasa la revisión');
  await p.pulsar('Ver todos los niveles');
  await p.escribir('Estado', 'Cerrado');
  await p.ver('Ya se revisó');
});

caso('Consulta solo ve lo que le dieron y no puede editar', async () => {
  const a = await entrar('Administra'), l = await entrar('Consulta');
  await l.ver('Todavía no hay proyectos');
  await a.ver('Recorrido');
  await a.ir('/administracion');
  await a.pulsar('Cambiar', datos.correos.Consulta);
  await a.evaluar(correo => [...document.querySelectorAll('.cuentas li')].find(x => x.textContent.includes(correo)).querySelectorAll('.casilla').values().find(x => x.textContent.includes('Recorrido')).querySelector('input').click(), datos.correos.Consulta);
  await a.pulsar('Guardar acceso', datos.correos.Consulta);
  await a.ver('Acceso de Consulta actualizado.');
  await l.ir(ruta('/costos'));
  await l.ver('Licencias');
  const texto = await l.evaluar(() => document.body.innerText);
  for (const x of ['Registrar un costo', 'Fijar el presupuesto', 'Corregir o anular']) assert.equal(texto.includes(x), false, x);
});

caso('agregar una pieza a bodega y encontrarla con los filtros', async () => {
  const a = gente.Administra;
  await a.ir(`/p/${datos.tiendas}/inventario`);
  await a.ver('Todavía no hay piezas en bodega.');
  await a.pulsar('Agregar a bodega');
  const lugar = await a.evaluar(() => document.querySelector('select[name=lugar]').options[1].text);
  for (const [campo, valor] of [['Nombre', 'Cable de conexión'], ['Categoría', 'Repuesto'], ['Costo por unidad', '12.5'], ['Moneda', 'MXN'], ['Bodega', lugar], ['Cantidad', '8'], ['Motivo', 'Compra']]) await a.escribir(campo, valor, 'Guardar en bodega');
  await a.pulsar('Guardar en bodega');
  await a.ver('Piezas agregadas a bodega.');
  await a.ver('1 pieza en la lista, 8 unidades libres.');
  await a.escribir('Buscar pieza', 'CONEXION');  // Sin acento y en mayúsculas también la encuentra.
  await a.ver('1 pieza en la lista');
  await a.pulsar(`Cable de conexión, ${lugar}: 8`);
  await a.ver(`Cable de conexión, ${lugar}`);
  await a.ver('8 en total.');
  await a.escribir('Buscar pieza', 'no existe');
  await a.ver('Ninguna pieza coincide.');
  await a.pulsar('Quitar filtros');
  await a.ver('1 pieza en la lista');
});

caso('el panel de reportes y la agenda cambian con lo que se elige', async () => {
  const a = gente.Administra;
  await a.ir(`/p/${datos.tiendas}/reportes`);
  await a.ver('Estado de los activos por país');
  await a.pulsar('Piezas libres 8');
  await a.ver('Piezas en bodega por país');
  assert.equal(await a.evaluar(() => new URLSearchParams(location.search).get('ver')), 'piezas');
  await a.ir(`/p/${datos.tiendas}/agenda`);
  await a.ver('Mapa de');
  const [etiqueta, visitas] = await a.evaluar(() => { const b = document.querySelector('.dias-mes button'); return [b.getAttribute('aria-label'), b.lastElementChild.textContent]; });
  await a.pulsar(etiqueta);
  await a.ver('Ver todo el mes');
  assert.equal(await a.evaluar(() => document.querySelectorAll('.visitas-mes tbody tr').length), Number(visitas));
  // Un solo lugar elegido no deja el mapa en blanco: los países siguen a la vista y se vuelve con un botón.
  await a.esperar(() => !!document.querySelector('.mapa-ref g[role=button]'), 'un círculo del mapa');
  await a.evaluar(() => document.querySelector('.mapa-ref g[role=button]').dispatchEvent(new MouseEvent('click', { bubbles: true })));
  await a.ver('Ver todos los lugares');
  await a.esperar(() => !!document.querySelector('.contornos path'), 'los países del mapa');
  await a.pulsar('Ver todos los lugares');
  // Un clic en el país elige sus lugares.
  await a.esperar(() => !!document.querySelector('.contornos .con-lugares') && !new URLSearchParams(location.search).get('sitios'), 'un país con visitas');
  await a.evaluar(() => document.querySelector('.contornos .con-lugares').dispatchEvent(new MouseEvent('click', { bubbles: true })));
  await a.ver('Ver todos los lugares');
});

caso('ninguna pantalla se desborda en un teléfono', async () => {
  const a = gente.Administra;
  for (const ancho of [320, 390]) {
    await a.tamano(ancho, 800);
    for (const r of [ruta(''), ruta('/proyectos'), ruta('/ordenes'), ruta(`/ordenes/${orden}`), ruta('/costos'), ruta('/riesgos'), ruta('/reportes'), ...['/reportes', '/inventario', '/agenda', '/costos'].map(x => `/p/${datos.tiendas}${x}`), '/administracion', '/plantillas', '/nuevo-proyecto']) {
      await a.ir(r);
      await a.evaluar(() => new Promise(bien => { const mirar = () => document.querySelector('h1, h2') && !document.body.innerText.includes('Cargando datos') ? bien(true) : setTimeout(mirar, 50); mirar(); }));
      assert.ok(await a.evaluar(() => document.documentElement.scrollWidth) <= ancho, `${r} se desborda a ${ancho} px`);
      assert.ok(await a.evaluar(() => { const m = document.querySelector('.matriz'); return !m || m.scrollWidth <= m.parentElement.clientWidth; }), `La matriz se corta a ${ancho} px`);
    }
  }
});

caso('cerrar la sesión impide volver a entrar sin contraseña', async () => {
  const c = gente.Coordina;
  await c.tamano(390, 844);
  await c.pulsar('Menú');
  await c.pulsar('Cerrar sesión');
  await c.ver('Iniciar sesión');
  await c.ir(ruta('/costos'));
  await c.ver('Iniciar sesión');
});
