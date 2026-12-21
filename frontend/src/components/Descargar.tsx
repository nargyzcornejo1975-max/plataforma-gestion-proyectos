import { useState } from 'react';
import { descargar } from '../api';
import { useEnvio } from './formulario';
import { Icono } from './Icono';

/** Descarga un CSV con los filtros de la pantalla. Si el servidor lo niega, se ve el motivo en lugar de un archivo roto. */
export function Descargar({ ruta, texto = 'Exportar CSV' }: { ruta: string; texto?: string }) {
  const { ocupado, error, intentar } = useEnvio(), [listo, setListo] = useState(false);
  return (
    <span className="descargar">
      <button type="button" className="boton segundo" disabled={ocupado} onClick={() => { setListo(false); void intentar(async () => { await descargar(ruta); setListo(true); }); }}><Icono nombre="descargar" />{ocupado ? 'Preparando' : texto}</button>
      {error && <span role="alert" className="error chico">{error.message}</span>}
      <span role="status" className="solo-lector">{listo && 'Archivo descargado.'}</span>
    </span>
  );
}
