// Arranca la API en http://127.0.0.1:8000. Uso: node scripts/api.mjs  (PYTHON_VENV cambia el entorno)
// Sin recarga automática: en Windows, uvicorn --reload cierra también este proceso. Reinícialo tras cambiar el código.
import { spawn, spawnSync } from 'node:child_process';
import { homedir } from 'node:os';
import { fileURLToPath } from 'node:url';

spawnSync(process.execPath, [fileURLToPath(new URL('pg.mjs', import.meta.url)), 'iniciar'], { stdio: 'inherit' });
const venv = process.env.PYTHON_VENV ?? homedir() + '/.venvs/project-operations';
spawn(venv + '/Scripts/python.exe', ['-X', 'utf8', '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000'],
  { cwd: fileURLToPath(new URL('../backend/', import.meta.url)), stdio: 'inherit' }).on('exit', n => process.exit(n ?? 0));
