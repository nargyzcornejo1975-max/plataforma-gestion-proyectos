import { useEffect, useState, type FormEvent } from 'react';
import { enviar } from '../api';
import { useEnvio } from '../components/formulario';
import { Marca } from '../components/Marca';

/** Elegir la contraseña con un enlace de un solo uso. No necesita sesión.
 *  El código viaja después de «#»: el navegador no lo envía al servidor ni queda en sus registros. */
export function Clave() {
  const [codigo] = useState(() => location.hash.slice(1));
  const [lista, setLista] = useState(false), [distintas, setDistintas] = useState(false);
  const { ocupado, error, intentar } = useEnvio();
  useEffect(() => history.replaceState(null, '', location.pathname), []);

  const guardar = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    // Sin recortar espacios: una contraseña puede llevarlos.
    const datos = new FormData(e.currentTarget), clave = String(datos.get('clave'));
    setDistintas(clave !== datos.get('otra'));
    if (clave === datos.get('otra')) void intentar(async () => { await enviar('POST', '/session/password', { codigo, clave }); setLista(true); });
  };
  return (
    <main className="acceso">
      {lista || !codigo ? (
        <div className="bloque">
          <Marca lado={44} />
          <h1>{lista ? 'Contraseña guardada' : 'Falta el enlace completo'}</h1>
          <p>{lista ? 'Ya puedes entrar con tu correo y tu contraseña nueva.' : 'Abre el enlace tal como te lo dieron. Si ya lo usaste o recargaste la página, ábrelo otra vez o pide uno nuevo a quien administra.'}</p>
          <a className="boton" href="/">Ir a iniciar sesión</a>
        </div>
      ) : (
        <form className="bloque" onSubmit={guardar}>
          <Marca lado={44} />
          <h1>Elige tu contraseña</h1>
          <label>Contraseña nueva<span className="campo"><input name="clave" type="password" autoComplete="new-password" required minLength={12} maxLength={256} autoFocus /></span><span className="suave chico">Al menos 12 caracteres.</span></label>
          <label>Escríbela otra vez<span className="campo"><input name="otra" type="password" autoComplete="new-password" required /></span></label>
          <p className="error" role="alert">{distintas ? 'Las dos contraseñas no coinciden.' : error?.message}</p>
          <button type="submit" className="boton" disabled={ocupado}>{ocupado ? 'Guardando' : 'Guardar contraseña'}</button>
        </form>
      )}
    </main>
  );
}
