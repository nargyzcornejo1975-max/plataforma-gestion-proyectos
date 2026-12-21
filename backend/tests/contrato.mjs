// Calcula las mismas respuestas con el código independiente en JavaScript, para compararlas con la API real.
import { readFileSync } from 'node:fs';
import { crearApi } from '../../frontend/dev/api.mjs';
import { load } from '../../design/data.mjs';

const api = crearApi(load(process.argv[2]));
const rutas = JSON.parse(readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(rutas.map(r => { const u = new URL(r, 'http://x'); return api(decodeURIComponent(u.pathname), u.searchParams); })));
