// Maneja el Chrome ya instalado con su protocolo de depuración (CDP). No añade dependencias: Node trae WebSocket.
import { spawn } from 'node:child_process';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const RUTAS = [process.env.NAVEGADOR, 'C:/Program Files/Google/Chrome/Application/chrome.exe', '/usr/bin/google-chrome', '/usr/bin/chromium'];
const espera = ms => new Promise(r => setTimeout(r, ms));

export async function abrirNavegador() {
  const programa = RUTAS.find(r => r && existsSync(r));
  if (!programa) throw new Error('No se encontró Chrome. Indica la ruta de un navegador basado en Chromium en NAVEGADOR.');
  const perfil = mkdtempSync(join(tmpdir(), 'recorrido-'));  // Perfil vacío: no toca el navegador de la persona.
  const proceso = spawn(programa, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${perfil}`, '--no-first-run', '--no-default-browser-check', '--disable-extensions', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
  const direccion = await new Promise((bien, mal) => {
    let texto = '';
    proceso.stderr.on('data', d => { texto += d; const m = /listening on (ws:\S+)/.exec(texto); if (m) bien(m[1]); });
    proceso.on('exit', () => mal(new Error('El navegador se cerró al arrancar.')));
    setTimeout(() => mal(new Error('El navegador no respondió.')), 20_000).unref();
  });
  const ws = new WebSocket(direccion), pendientes = new Map(), oyentes = new Set();
  await new Promise((bien, mal) => { ws.onopen = bien; ws.onerror = mal; });
  let n = 0;
  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (!m.id) return oyentes.forEach(f => f(m));
    const { bien, mal } = pendientes.get(m.id);
    pendientes.delete(m.id);
    m.error ? mal(new Error(m.error.message)) : bien(m.result);
  };
  const pedir = (method, params = {}, sessionId) => new Promise((bien, mal) => { pendientes.set(++n, { bien, mal }); ws.send(JSON.stringify({ id: n, method, params, sessionId })); });

  /** Cada persona usa su propio contexto: cookies separadas, como si fueran dos equipos. */
  async function persona(origen, ancho = 1280, alto = 900) {
    const { browserContextId } = await pedir('Target.createBrowserContext');
    const { targetId } = await pedir('Target.createTarget', { url: 'about:blank', browserContextId });
    const { sessionId } = await pedir('Target.attachToTarget', { targetId, flatten: true });
    const cdp = (m, p) => pedir(m, p, sessionId), errores = [];
    oyentes.add(m => {
      if (m.sessionId !== sessionId) return;
      if (m.method === 'Runtime.exceptionThrown') errores.push(m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text);
      if (m.method === 'Network.responseReceived' && m.params.response.status >= 500) errores.push(`${m.params.response.status} ${m.params.response.url}`);
    });
    await Promise.all(['Page.enable', 'Runtime.enable', 'DOM.enable', 'Network.enable'].map(x => cdp(x)));
    const tamano = (w, h) => cdp('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 700 });
    await tamano(ancho, alto);

    const evaluar = async (fn, ...args) => {
      const r = await cdp('Runtime.evaluate', { expression: `(${fn})(...${JSON.stringify(args)})`, awaitPromise: true, returnByValue: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
      return r.result.value;
    };
    async function hasta(fn, args, que) {
      const limite = Date.now() + 10_000;
      for (;;) {
        // Durante una navegación la página anterior desaparece y la evaluación falla: se vuelve a intentar.
        const v = await evaluar(fn, ...args).catch(() => null);
        if (v) return v;
        if (Date.now() > limite) throw new Error(`No apareció: ${que}\nEn pantalla:\n${await evaluar(() => document.body.innerText.slice(0, 1500))}`);
        await espera(60);
      }
    }
    /** Deja el elemento marcado y a la vista. Busca por lo que lee una persona: nombre accesible o etiqueta. */
    const buscar = (tipo, texto, dentro) => hasta((tipo, texto, dentro) => {
      const limpio = e => (e.getAttribute('aria-label') ?? e.textContent).replace(/\s+/g, ' ').trim();
      const visible = e => e.checkVisibility() && !e.disabled;
      const raices = dentro ? [...document.querySelectorAll('section, li, .recurso, details[open], form')].filter(e => e.textContent.includes(dentro) && visible(e)).sort((a, b) => a.textContent.length - b.textContent.length) : [document];
      // La parte más pequeña que contiene el texto y también el elemento pedido.
      const e = raices.map(raiz => tipo === 'campo'
        ? [...raiz.querySelectorAll('label')].filter(l => (l.querySelector(':scope > span:first-child') ?? l).textContent.replace(/ \(opcional\)$/, '').trim() === texto || l.firstChild?.nodeValue === texto).map(l => l.querySelector('input, select')).find(x => x && visible(x))
        : [...raiz.querySelectorAll('button, a, summary')].find(x => visible(x) && limpio(x) === texto)).find(Boolean);
      if (!e) return null;
      document.querySelector('[data-e2e]')?.removeAttribute('data-e2e');
      e.setAttribute('data-e2e', '');
      e.scrollIntoView({ block: 'center', behavior: 'instant' });
      return true;
    }, [tipo, texto, dentro ?? null], `${tipo} «${texto}»${dentro ? ` en «${dentro}»` : ''}`);

    /** Espera a que el elemento deje de moverse: mientras llegan datos, el contenido de arriba lo empuja. */
    const quieto = () => evaluar(async () => {
      const donde = () => { const e = document.querySelector('[data-e2e]'); return e && !document.body.innerText.includes('Cargando datos') ? JSON.stringify(e.getBoundingClientRect()) : Math.random(); };
      for (let antes = donde(), iguales = 0, i = 0; iguales < 4 && i < 100; i++) {
        await new Promise(r => setTimeout(r, 40));
        const ahora = donde();
        iguales = ahora === antes ? iguales + 1 : 0;
        antes = ahora;
      }
    });
    async function pulsar(texto, dentro) {
      await buscar('botón', texto, dentro);
      await quieto();
      await buscar('botón', texto, dentro);
      const r = await evaluar(() => {
        const e = document.querySelector('[data-e2e]'), b = e.getClientRects()[0], x = b.x + b.width / 2, y = b.y + b.height / 2, encima = document.elementFromPoint(x, y);
        return { x, y, tapado: !(e.contains(encima) || encima?.contains(e)) && encima?.outerHTML.slice(0, 120) };
      });
      if (r.tapado) throw new Error(`«${texto}» está tapado por ${r.tapado}`);
      for (const type of ['mousePressed', 'mouseReleased']) await cdp('Input.dispatchMouseEvent', { type, x: r.x, y: r.y, button: 'left', clickCount: 1 });
    }
    async function escribir(campo, valor, dentro) {
      await buscar('campo', campo, dentro);
      const lista = await evaluar(v => {
        const e = document.querySelector('[data-e2e]');
        if (e.tagName !== 'SELECT') { e.focus(); e.select(); return false; }
        const o = [...e.options].find(o => o.text === v);
        if (!o) throw new Error(`«${v}» no está en la lista: ${[...e.options].map(o => o.text)}`);
        Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set.call(e, o.value);
        e.dispatchEvent(new Event('change', { bubbles: true }));
        return true;
      }, String(valor));
      if (!lista) await cdp('Input.insertText', { text: String(valor) });
    }
    return {
      errores, tamano, evaluar, pulsar, escribir,
      ir: ruta => cdp('Page.navigate', { url: origen + ruta }),
      ver: texto => hasta(t => document.body?.innerText.replace(/\s+/g, ' ').includes(t), [texto], `el texto «${texto}»`),
      esperar: (fn, que) => hasta(fn, [], que),
      noEsta: texto => hasta(t => !document.body.innerText.replace(/\s+/g, ' ').includes(t), [texto], `que desapareciera «${texto}»`),
      intro: async () => { for (const type of ['keyDown', 'keyUp']) await cdp('Input.dispatchKeyEvent', { type, key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: type === 'keyDown' ? '\r' : undefined }); },
      async archivo(campo, ruta) {
        await buscar('campo', campo);
        const { root } = await cdp('DOM.getDocument'), { nodeId } = await cdp('DOM.querySelector', { nodeId: root.nodeId, selector: '[data-e2e]' });
        await cdp('DOM.setFileInputFiles', { nodeId, files: [ruta] });
      },
      foto: async () => Buffer.from((await cdp('Page.captureScreenshot')).data, 'base64'),
    };
  }
  return {
    persona,
    async cerrar() {
      await pedir('Browser.close').catch(() => {});
      ws.close();
      await Promise.race([new Promise(r => proceso.exitCode === null ? proceso.on('exit', r) : r()), espera(5000)]);
      rmSync(perfil, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
    },
  };
}
