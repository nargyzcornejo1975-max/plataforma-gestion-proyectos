import type { NombreIcono } from './components/Icono';

export interface Modulo { id: string; nombre: string; ruta: string; icono: NombreIcono; secundario?: boolean }

/** Módulos que la plataforma sabe mostrar. Administración no está aquí: es de la organización y depende del permiso, no del proyecto. Cada proyecto activa los suyos. */
export const MODULOS: Modulo[] = [
  { id: 'proyectos', nombre: 'Proyectos', ruta: '/proyectos', icono: 'proyectos' },
  { id: 'activos', nombre: 'Activos', ruta: '/activos', icono: 'activos' },
  { id: 'ordenes', nombre: 'Órdenes', ruta: '/ordenes', icono: 'ordenes' },
  { id: 'agenda', nombre: 'Agenda', ruta: '/agenda', icono: 'agenda' },
  { id: 'inventario', nombre: 'Inventario', ruta: '/inventario', icono: 'inventario' },
  { id: 'costos', nombre: 'Costos', ruta: '/costos', icono: 'costos' },
  { id: 'reportes', nombre: 'Reportes', ruta: '/reportes', icono: 'reportes' },
  { id: 'personal', nombre: 'Personal', ruta: '/personal', icono: 'personal', secundario: true },
  { id: 'riesgos', nombre: 'Riesgos', ruta: '/riesgos', icono: 'riesgos', secundario: true },
];
