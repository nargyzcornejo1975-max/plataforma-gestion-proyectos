import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { consulta, useApi, type Resumen } from '../api';
import { Icono } from '../components/Icono';
import { nombreAvance, useProyecto } from '../components/Marco';
import { useSesion } from '../components/Sesion';
import { Anillo, Carga, CrearOrden, CrearProyecto, Estado, Mensaje, Progreso } from '../components/piezas';
import { millones, numero, porcentaje } from '../formato';

export function Inicio() {
  const p = useProyecto();
  const resumen = useApi<Resumen>(`/projects/${p.id}/summary`);
  const ir = useNavigate();
  const [texto, setTexto] = useState('');
  const usa = (modulo: string) => p.modulos.includes(modulo), { puede } = useSesion();

  return (
    <>
      <div className="fila entre">
        <h1>Portafolio</h1>
        <div className="fila" style={{ flex: '0 1 640px' }}>
          {usa('activos') && <form className="campo buscador" role="search" onSubmit={e => { e.preventDefault(); ir(p.ruta + '/activos' + consulta({ q: texto.trim() })); }}>
            <Icono nombre="buscar" lado={17} />
            <input type="search" aria-label="Buscar activo, serie u orden" placeholder="Buscar activo, serie u orden" value={texto} onChange={e => setTexto(e.target.value)} />
          </form>}
          <CrearProyecto />
        </div>
      </div>
      <Carga de={resumen}>
        {r => {
          const tope = Math.max(1, ...r.visitas.dias.map(x => x.cantidad));
          const uso = r.presupuesto.asignado ? r.presupuesto.usado / r.presupuesto.asignado : null;
          return (
            <div className="tablero">
              {p.total === 0 ? (
                <div className="ancho">
                  <Mensaje titulo={p.nombre}>
                    {usa('activos')
                      ? <><p>Este proyecto todavía no tiene {p.unidad}. Al registrar el primero aparecerá aquí su avance.</p>{puede('assets.write') && <Link className="boton" to={p.ruta + '/activos/nuevo'}><Icono nombre="mas" />Registrar activo</Link>}</>
                      : <><p>Este proyecto todavía no tiene órdenes. Al crear la primera aparecerá aquí su avance.</p><CrearOrden p={p} /></>}
                  </Mensaje>
                </div>
              ) : <>
              <section className="bloque oscuro avance">
                <h2>{p.nombre}</h2>
                <Anillo valor={p.avanceFisico}><strong>{porcentaje(p.avanceFisico)}</strong>{nombreAvance(p)}</Anillo>
                <p className="fila entre"><span>Avance ponderado por fases</span><b>{porcentaje(r.avancePonderado, 1)}</b></p>
                <dl>{r.estados.map(e => <div key={e.nombre}><dt>{e.nombre}</dt><dd>{numero(e.cantidad)}</dd></div>)}</dl>
              </section>
              <section className="bloque mapa">
                <div className="fila entre"><h2>{usa('activos') ? 'Activos' : 'Órdenes'} por {r.nivel.toLowerCase()} y estado</h2><div className="leyenda">{r.estados.map(e => <Estado key={e.nombre} de={e} />)}</div></div>
                <ul className="mekko">
                  {r.paises.map(x => (
                    <li key={x.id} style={{ flexGrow: x.total, flexBasis: 0 }}>
                      <header><b>{x.nombre}</b><span className="suave">{porcentaje(x.avanceFisico)}</span></header>
                      {x.estados.filter(e => e.cantidad).map(e => !usa('activos') ? <span key={e.nombre} className={e.tono} style={{ flexGrow: e.cantidad }}><span className="solo-lector">{e.nombre}: </span>{e.cantidad}</span> : (
                        <Link key={e.nombre} className={e.tono} style={{ flexGrow: e.cantidad }} to={p.ruta + '/activos' + consulta({ nodo: x.id, estado: e.nombre })} aria-label={`${x.nombre}, ${e.nombre}: ${e.cantidad}`}>{e.cantidad}</Link>
                      ))}
                    </li>
                  ))}
                </ul>
                <p className="suave chico" style={{ marginTop: 12 }}>{usa('activos') ? `El porcentaje es el avance físico de cada ${r.nivel.toLowerCase()}. Elige un bloque para ver sus activos.` : `El porcentaje es lo terminado en cada ${r.nivel.toLowerCase()}.`}</p>
              </section>
              </>}
              {usa('proyectos') && r.porAprobar.fase && <section className="bloque aviso">
                <h2>{r.porAprobar.titulo}</h2>
                <p className="grande">{numero(r.porAprobar.cantidad)}</p>
                <p>{r.porAprobar.detalle}</p>
                <Link className="boton" style={{ marginTop: 16 }} to={p.ruta + '/proyectos' + consulta({ fase: r.porAprobar.fase })}>Revisar</Link>
              </section>}
              {usa('costos') && <section className="bloque">
                <h2>Presupuesto usado</h2>
                <p className="grande">{porcentaje(uso, 1)}</p>
                <p style={{ marginBottom: 22 }}>{millones(r.presupuesto.usado)} de {millones(r.presupuesto.asignado)} {r.presupuesto.moneda}</p>
                <Progreso valor={uso} nombre="Presupuesto usado" />
                <p style={{ marginTop: 14 }}><Link className="enlace" to={p.ruta + '/costos'}>Ver costos</Link></p>
              </section>}
              {usa('agenda') && r.visitas.dias.length > 0 && <section className="bloque">
                <div className="fila entre"><h2>Visitas de {r.visitas.periodo}</h2><span className="suave">{numero(r.visitas.dias.reduce((a, x) => a + x.cantidad, 0))} programadas</span></div>
                <ul className="columnas-dia">
                  {r.visitas.dias.map(x => (
                    <li key={x.dia}>
                      <span className="solo-lector">Día {x.dia}: {x.cantidad}</span>
                      <span aria-hidden="true">{x.cantidad}<i style={{ height: Math.max(3, x.cantidad / tope * 64) }} />{x.dia}</span>
                    </li>
                  ))}
                </ul>
                <Link className="enlace" to={p.ruta + '/agenda'}>Ver agenda y mapa</Link>
              </section>}
              {usa('activos') && <section className="bloque dato"><strong className="ojo">{numero(r.garantiasPorVencer)}</strong><div><h2>Garantías por vencer</h2><p className="suave chico">En los próximos {r.umbrales.diasPorVencer} días</p></div></section>}
              {usa('inventario') && <section className="bloque dato"><strong className="ojo">{numero(r.existenciasBajas)}</strong><div><h2>Existencias bajas</h2><p className="suave chico">Artículos con {r.umbrales.existenciaMinima} o menos disponibles</p></div></section>}
              {usa('riesgos') && <section className="bloque dato"><strong>{numero(r.riesgos)}</strong><div><h2><Link className="enlace" to={p.ruta + '/riesgos'}>Riesgos abiertos</Link></h2><p className="suave chico">En todo el proyecto</p></div></section>}
            </div>
          );
        }}
      </Carga>
    </>
  );
}
