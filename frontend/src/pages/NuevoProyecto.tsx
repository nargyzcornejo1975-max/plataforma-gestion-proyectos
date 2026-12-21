import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import { enviar, useApi, type PlantillaResumen, type ValorCampo } from '../api';
import { AvisoError, CampoDinamico, Casilla, claveDe, Entrada, useEnvio } from '../components/formulario';
import { rutaDe, useMarco } from '../components/Marco';
import { Carga } from '../components/piezas';
import { MODULOS } from '../modulos';

const CERO = 'cero';

export function NuevoProyecto() {
  const plantillas = useApi<{ items: PlantillaResumen[] }>('/templates');
  return (
    <>
      <h1>Crear proyecto</h1>
      <Carga de={plantillas}>{r => <Formulario plantillas={r.items.filter(x => x.versiones.length)} />}</Carga>
    </>
  );
}

function Formulario({ plantillas }: { plantillas: PlantillaResumen[] }) {
  const ir = useNavigate(), { refrescar } = useMarco(), { ocupado, error, intentar, campo } = useEnvio();
  const [nombre, setNombre] = useState('');
  const [claveEscrita, setClave] = useState<string | null>(null);
  const clave = claveEscrita ?? claveDe(nombre, '-', 20).toUpperCase();
  // El valor del selector es «código@versión», o «cero».
  const [origen, setOrigen] = useState(plantillas[0] ? `${plantillas[0].codigo}@${plantillas[0].versiones[0]!.version}` : CERO);
  const [codigo, version] = origen.split('@');
  const elegida = origen === CERO ? undefined : plantillas.find(x => x.codigo === codigo)?.versiones.find(v => v.version === Number(version));
  const disponibles = MODULOS.filter(m => !elegida || elegida.modulos.includes(m.id));
  const [quitados, setQuitados] = useState<string[]>([]);
  const inicialCero = ['proyectos', 'activos'];
  const [puestos, setPuestos] = useState<string[]>(inicialCero);
  const activo = (id: string) => elegida ? !quitados.includes(id) : puestos.includes(id);
  const marcar = (id: string, v: boolean) => elegida
    ? setQuitados(q => v ? q.filter(x => x !== id) : [...q, id])
    : setPuestos(q => v ? [...q, id] : q.filter(x => x !== id));
  const [atributos, setAtributos] = useState<Record<string, ValorCampo>>({});

  const guardar = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget), texto = (k: string) => String(f.get(k) ?? '').trim();
    void intentar(async () => {
      const r = await enviar<{ id: string }>('POST', '/projects', {
        nombre, clave, inicio: texto('inicio'), fin: texto('fin'), moneda: texto('moneda'), modulos: disponibles.filter(m => activo(m.id)).map(m => m.id),
        ...(elegida
          ? { plantilla: { codigo, version: Number(version) }, atributos: Object.fromEntries(elegida.campos.map(c => [c.clave, atributos[c.clave] ?? null])) }
          : { cero: { sector: texto('sector'), unidad: texto('unidad'), niveles: activo('activos') ? texto('niveles').split(',').map(x => x.trim()).filter(Boolean) : [] } }),
      });
      refrescar();
      ir(rutaDe(r.id));
    });
  };

  return (
    <form className="formulario" onSubmit={guardar}>
      <AvisoError error={error} />
      <section className="bloque">
        <h2>Datos generales</h2>
        <div className="rejilla">
          <Entrada etiqueta="Nombre" error={campo('nombre')}><input required maxLength={120} autoFocus value={nombre} onChange={e => setNombre(e.target.value)} /></Entrada>
          <Entrada etiqueta="Clave" nota="Aparece en la dirección. No se puede cambiar después." error={campo('clave')}>
            <input required minLength={2} maxLength={20} pattern="[A-Za-z0-9][A-Za-z0-9\-]+" title="Letras sin acento, números y guiones" value={clave} onChange={e => setClave(e.target.value.toUpperCase())} />
          </Entrada>
          <Entrada etiqueta="Inicio" error={campo('inicio')}><input type="date" name="inicio" required /></Entrada>
          <Entrada etiqueta="Fin" error={campo('fin')}><input type="date" name="fin" required /></Entrada>
          <Entrada etiqueta="Moneda de los reportes" error={campo('moneda')}><input name="moneda" required maxLength={40} defaultValue="MXN" /></Entrada>
        </div>
      </section>
      <section className="bloque">
        <h2>Punto de partida</h2>
        <div className="rejilla">
          <Entrada etiqueta="Plantilla" nota="Define los campos, las fases y los módulos." error={campo('plantilla')}>
            <select value={origen} onChange={e => { setOrigen(e.target.value); setQuitados([]); setAtributos({}); }}>
              {plantillas.flatMap(x => x.versiones.map(v => <option key={`${x.codigo}@${v.version}`} value={`${x.codigo}@${v.version}`}>{x.nombre}, versión {v.version}</option>))}
              <option value={CERO}>Empezar desde cero</option>
            </select>
          </Entrada>
          {!elegida && (
            <>
              <Entrada etiqueta="Sector" error={campo('cero.sector')}><input name="sector" required maxLength={120} placeholder="Comercio" /></Entrada>
              <Entrada etiqueta="Qué se cuenta" nota="Palabra en plural: equipos, tiendas, tareas." error={campo('cero.unidad')}><input name="unidad" required maxLength={40} placeholder="equipos" /></Entrada>
              {activo('activos') && (
                <Entrada etiqueta="Niveles de ubicación" nota="De mayor a menor, separados por comas." error={campo('cero.niveles')}><input name="niveles" required placeholder="Ciudad, Tienda" /></Entrada>
              )}
            </>
          )}
          {elegida?.campos.map(c => (
            <CampoDinamico key={c.clave} campo={c} valor={atributos[c.clave] ?? null} alCambiar={v => setAtributos(a => ({ ...a, [c.clave]: v }))} error={campo(`atributos.${c.clave}`)} />
          ))}
        </div>
        {!elegida && <p className="suave chico">Empieza con tres fases: Por hacer, En curso y Terminado.</p>}
      </section>
      <section className="bloque">
        <h2>Módulos</h2>
        <p className="suave chico">Solo los módulos marcados aparecen en el menú y responden en el servidor.</p>
        <div className="casillas">
          {disponibles.map(m => <Casilla key={m.id} marcada={activo(m.id)} alCambiar={v => marcar(m.id, v)}>{m.nombre}</Casilla>)}
        </div>
        {campo('modulos') && <p className="error">{campo('modulos')}</p>}
      </section>
      <div className="fila">
        <button type="submit" className="boton" disabled={ocupado || !disponibles.some(m => activo(m.id))}>{ocupado ? 'Creando' : 'Crear proyecto'}</button>
        <Link className="boton segundo" to="/">Cancelar</Link>
      </div>
    </form>
  );
}
