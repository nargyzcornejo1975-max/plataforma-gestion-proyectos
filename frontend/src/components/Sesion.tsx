import { createContext, useContext, useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { alTerminarSesion, enviar, ErrorApi, useApi, type DatosSesion } from '../api';
import { Marca } from './Marca';
import { Carga } from './piezas';

const Contexto = createContext<{ sesion: DatosSesion; salir: () => Promise<void>; puede: (permiso: string) => boolean } | null>(null);
export const useSesion = () => useContext(Contexto)!;

function Acceso({ alEntrar }: { alEntrar: (s: DatosSesion) => void }) {
  const [error, setError] = useState('');
  const [ocupado, setOcupado] = useState(false);
  const entrar = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setOcupado(true);
    setError('');
    try {
      alEntrar(await enviar<DatosSesion>('POST', '/session', { correo: f.get('correo'), clave: f.get('clave') }));
    } catch (x) {
      setError(x instanceof ErrorApi ? x.message : 'No se pudo iniciar sesión.');
      setOcupado(false);
    }
  };
  return (
    <main className="acceso">
      <form className="bloque" onSubmit={entrar}>
        <Marca lado={44} />
        <h1>Iniciar sesión</h1>
        <label>Correo<span className="campo"><input name="correo" type="email" autoComplete="username" required autoFocus /></span></label>
        <label>Contraseña<span className="campo"><input name="clave" type="password" autoComplete="current-password" required /></span></label>
        <p className="error" role="alert">{error}</p>
        <button type="submit" className="boton" disabled={ocupado}>{ocupado ? 'Entrando' : 'Entrar'}</button>
      </form>
    </main>
  );
}

/** Muestra la aplicación solo con sesión. Es comodidad: quien protege los datos es el servidor. */
export function ConSesion({ children }: { children: ReactNode }) {
  const inicial = useApi<DatosSesion>('/session');
  // undefined: manda lo que respondió el servidor al cargar. null: se cerró o venció.
  const [propia, setPropia] = useState<DatosSesion | null>();
  useEffect(() => alTerminarSesion(() => setPropia(null)), []);

  const sesion = propia === undefined ? inicial.datos : propia;
  if (sesion) {
    const salir = async () => { await enviar('DELETE', '/session'); setPropia(null); };
    // Solo decide qué botones se ven; el servidor vuelve a comprobar cada permiso.
    const puede = (permiso: string) => sesion.permisos.includes(permiso);
    return <Contexto value={{ sesion, salir, puede }}>{children}</Contexto>;
  }
  if (propia === null || inicial.error?.estado === 401) return <Acceso alEntrar={setPropia} />;
  return <main className="marco"><Carga de={inicial}>{() => null}</Carga></main>;
}
