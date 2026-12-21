// Servidor local mínimo para revisar las maquetas (solo 127.0.0.1).
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { basename } from 'node:path';

createServer(async (q, s) => {
  try {
    const f = basename(new URL(q.url, 'http://localhost').pathname) || 'Main.dc.html';
    s.setHeader('content-type', 'text/html; charset=utf-8');
    s.end(await readFile(new URL('project/' + f, import.meta.url)));
  } catch { s.statusCode = 404; s.end(); }
}).listen(4173, '127.0.0.1', () => console.log('http://localhost:4173/Main.dc.html'));
