import '@fontsource-variable/libre-franklin';
import './styles/tokens.css';
import './styles/app.css';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { createBrowserRouter, Link, Navigate, RouterProvider } from 'react-router';
import { Marco, useMarco } from './components/Marco';
import { ConSesion } from './components/Sesion';
import { CrearProyecto, Mensaje } from './components/piezas';
import { Activos } from './pages/Activos';
import { Administracion } from './pages/Administracion';
import { Agenda } from './pages/Agenda';
import { ListaCampo, OrdenCampo } from './pages/Campo';
import { Clave } from './pages/Clave';
import { Costos } from './pages/Costos';
import { FormActivo } from './pages/FormActivo';
import { FormOrden } from './pages/FormOrden';
import { Inventario } from './pages/Inventario';
import { Inicio } from './pages/Inicio';
import { NuevoProyecto } from './pages/NuevoProyecto';
import { Personal } from './pages/Personal';
import { Riesgos } from './pages/Riesgos';
import { Reportes } from './pages/Reportes';
import { EditorPlantilla, Plantillas } from './pages/Plantillas';
import { Proyectos } from './pages/Proyectos';

function Entrada() {
  const { proyecto } = useMarco();
  return proyecto ? <Navigate to={proyecto.ruta} replace /> : <Mensaje titulo="Todavía no hay proyectos"><p>Crea el primero desde una plantilla o desde cero.</p><CrearProyecto /></Mensaje>;
}

const rutas = createBrowserRouter([{
  element: <Marco />,
  children: [
    { index: true, element: <Entrada /> },
    { path: 'nuevo-proyecto', element: <NuevoProyecto /> },
    { path: 'administracion', element: <Administracion /> },
    { path: 'plantillas', element: <Plantillas /> },
    { path: 'plantillas/:codigo/:version', element: <EditorPlantilla /> },
    {
      path: 'p/:proyecto',
      children: [
        { index: true, element: <Inicio /> },
        { path: 'proyectos', element: <Proyectos /> },
        { path: 'activos', element: <Activos /> },
        { path: 'activos/nuevo', element: <FormActivo /> },
        { path: 'activos/:activo/editar', element: <FormActivo /> },
        { path: 'ordenes', element: <ListaCampo /> },
        { path: 'ordenes/nueva', element: <FormOrden key="nueva" /> },
        { path: 'ordenes/:orden/editar', element: <FormOrden key="editar" /> },
        { path: 'ordenes/:orden', element: <OrdenCampo /> },
        { path: 'agenda', element: <Agenda /> },
        { path: 'reportes', element: <Reportes /> },
        { path: 'costos', element: <Costos /> },
        { path: 'riesgos', element: <Riesgos /> },
        { path: 'personal', element: <Personal /> },
        { path: 'inventario', element: <Inventario /> },
        { path: 'administracion', element: <Navigate to="/administracion" replace /> },
      ],
    },
    { path: '*', element: <Mensaje titulo="Esta página no existe"><Link className="boton" to="/">Ir a Inicio</Link></Mensaje> },
  ],
}]);

createRoot(document.getElementById('raiz')!).render(<StrictMode>{location.pathname === '/clave' ? <Clave /> : <ConSesion><RouterProvider router={rutas} /></ConSesion>}</StrictMode>);
