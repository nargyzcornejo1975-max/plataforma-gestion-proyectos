// Crea las bases y los usuarios del proyecto en el PostgreSQL local. Se puede repetir sin perder datos.
// psql pide la contraseña del administrador en la consola: este script no la lee ni la guarda.
// Uso: node scripts/crear_base.mjs [--puerto 5432] [--salida backend/.env]
import { spawnSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const arg = (n, def) => { const i = process.argv.indexOf('--' + n); return i > 0 ? process.argv[i + 1] : def; };
const raiz = fileURLToPath(new URL('..', import.meta.url));
const puerto = arg('puerto', '5432'), salida = resolve(raiz, arg('salida', 'backend/.env'));
const psql = [process.env.PSQL, 'C:/Program Files/PostgreSQL/17/bin/psql.exe'].find(p => p && existsSync(p)) ?? 'psql';

const DUENO = 'project_operations_owner', APP = 'project_operations_app', BASES = ['project_operations', 'project_operations_test'];

// Si ya hay un .env se conservan sus contraseñas; si no, se generan al azar.
const previo = existsSync(salida) ? readFileSync(salida, 'utf8') : '';
const clave = usuario => previo.match(new RegExp(`//${usuario}:([^@]+)@`))?.[1] ?? randomBytes(24).toString('hex');
const claveDueno = clave(DUENO), claveApp = clave(APP);

// El dueño crea y migra tablas. La aplicación solo lee y escribe filas, y no puede cambiar la estructura.
const sql = `
\\set ON_ERROR_STOP on
\\getenv clave_dueno PO_CLAVE_DUENO
\\getenv clave_app PO_CLAVE_APP
SELECT format('CREATE ROLE %I', r) FROM unnest(ARRAY['${DUENO}', '${APP}']) r WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = r) \\gexec
ALTER ROLE ${DUENO} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD :'clave_dueno';
ALTER ROLE ${APP} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD :'clave_app';
${BASES.map(b => `
SELECT 'CREATE DATABASE ${b} OWNER ${DUENO} ENCODING ''UTF8'' TEMPLATE template0' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '${b}') \\gexec
REVOKE ALL ON DATABASE ${b} FROM PUBLIC;
GRANT CONNECT ON DATABASE ${b} TO ${APP};
\\connect ${b}
GRANT USAGE ON SCHEMA public TO ${APP};
ALTER DEFAULT PRIVILEGES FOR ROLE ${DUENO} IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ${APP};
ALTER DEFAULT PRIVILEGES FOR ROLE ${DUENO} IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO ${APP};
-- Las extensiones las instala el administrador; hacen falta para impedir horarios solapados.
CREATE EXTENSION IF NOT EXISTS btree_gist;`).join('\n')}
`;

if (!process.env.PGPASSWORD) console.log('Escribe la contraseña del usuario administrador "postgres" cuando se pida. No se mostrará al teclear.');
const r = spawnSync(psql, ['-X', '-q', '-h', 'localhost', '-p', puerto, '-U', 'postgres', '-d', 'postgres', '-f', '-'], {
  input: sql, stdio: ['pipe', 'inherit', 'inherit'], env: { ...process.env, PO_CLAVE_DUENO: claveDueno, PO_CLAVE_APP: claveApp },
});
if (r.error || r.status !== 0) {
  console.error(r.error?.code === 'ENOENT' ? 'No se encontró psql.' : 'No se pudo crear la base. No se escribió ningún archivo.');
  process.exit(1);
}

const url = (u, c, b) => `postgresql+psycopg://${u}:${c}@localhost:${puerto}/${b}`;
mkdirSync(dirname(salida), { recursive: true });
writeFileSync(salida, `# Generado por scripts/crear_base.mjs. No se sube al repositorio.
DATABASE_URL=${url(APP, claveApp, BASES[0])}
MIGRATION_DATABASE_URL=${url(DUENO, claveDueno, BASES[0])}
TEST_DATABASE_URL=${url(APP, claveApp, BASES[1])}
TEST_MIGRATION_DATABASE_URL=${url(DUENO, claveDueno, BASES[1])}
`);
console.log(`Listo: bases ${BASES.join(' y ')} creadas. La conexión quedó en ${arg('salida', 'backend/.env')}.`);
