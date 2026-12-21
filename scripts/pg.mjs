// PostgreSQL portátil del proyecto: solo escucha en este equipo y no necesita permisos de administrador.
// Uso: node scripts/pg.mjs preparar | iniciar | detener | estado
import { spawnSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { existsSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const PUERTO = '5433', pg = fileURLToPath(new URL('../.pg/', import.meta.url)), bin = pg + 'pgsql/bin/', datos = pg + 'data', claveAdmin = pg + 'admin.txt';
const correr = (exe, args, extra = {}) => spawnSync(bin + exe, args, { stdio: 'inherit', ...extra }).status ?? 1;
const activo = () => spawnSync(bin + 'pg_ctl.exe', ['status', '-D', datos], { stdio: 'ignore' }).status === 0;
const salir = (n, t) => { if (t) console.log(t); process.exit(n); };

const iniciar = () => {
  if (activo()) return console.log('PostgreSQL ya estaba activo.');
  // Sin heredar la consola: el servidor sigue vivo cuando este script termina.
  const r = spawnSync(bin + 'pg_ctl.exe', ['start', '-w', '-D', datos, '-l', pg + 'servidor.log', '-o', `-p ${PUERTO} -c listen_addresses=localhost`], { stdio: 'ignore' });
  if (r.status !== 0) salir(1, 'PostgreSQL no arrancó. Revisa .pg/servidor.log.');
  console.log(`PostgreSQL activo en localhost:${PUERTO}.`);
};

if (!existsSync(bin + 'pg_ctl.exe')) salir(1, 'Falta PostgreSQL en .pg/pgsql.');
switch (process.argv[2]) {
  case 'preparar': {
    if (!existsSync(datos)) {
      writeFileSync(claveAdmin, randomBytes(24).toString('hex'));
      if (correr('initdb.exe', ['-D', datos, '-U', 'postgres', '-E', 'UTF8', '--locale=C', '-A', 'scram-sha-256', '--pwfile', claveAdmin], { stdio: ['ignore', 'ignore', 'inherit'] })) {
        rmSync(datos, { recursive: true, force: true });
        salir(1, 'No se pudo crear el directorio de datos.');
      }
    }
    iniciar();
    const r = spawnSync(process.execPath, [fileURLToPath(new URL('crear_base.mjs', import.meta.url)), '--puerto', PUERTO], { stdio: 'inherit', env: { ...process.env, PSQL: bin + 'psql.exe', PGPASSWORD: readFileSync(claveAdmin, 'utf8') } });
    salir(r.status ?? 1);
  }
  case 'iniciar': iniciar(); break;
  case 'detener': if (activo()) correr('pg_ctl.exe', ['stop', '-m', 'fast', '-D', datos]); else console.log('PostgreSQL ya estaba detenido.'); break;
  case 'estado': console.log(activo() ? `Activo en localhost:${PUERTO}.` : 'Detenido.'); break;
  default: salir(1, 'Uso: node scripts/pg.mjs preparar | iniciar | detener | estado');
}
