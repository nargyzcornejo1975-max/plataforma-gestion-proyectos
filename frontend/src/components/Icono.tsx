const TRAZOS = {
  inicio: 'M3 11l9-7 9 7v9H3z',
  proyectos: 'M3 5h7l2 3h9v11H3z',
  activos: 'M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9',
  ordenes: 'M6 3h12v18H6zM9 8h6M9 12h6M9 16h3',
  personal: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-7 7-7s7 3 7 7M16 3.5a4 4 0 0 1 0 7M18 14.5c2.5 1 4 3.5 4 6.5',
  agenda: 'M4 5h16v16H4zM4 10h16M8 3v4M16 3v4',
  inventario: 'M4 4h16v5H4zM5 9v11h14V9M10 13h4',
  costos: 'M4 6h16v13H4zM4 10h16M8 15h4',
  riesgos: 'M12 4l9 16H3zM12 10v4M12 17v.5',
  reportes: 'M5 20V11M11 20V4M17 20v-7M3 20h18',
  administracion: 'M4 7h10M18 7h2M4 17h2M10 17h10M16 5v4M8 15v4',
  buscar: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM16 16l5 5',
  mas: 'M12 5v14M5 12h14',
  listo: 'M5 12l5 5 9-10',
  abajo: 'M5 9l7 7 7-7',
  salir: 'M14 4h6v16h-6M15 12H4M8 8l-4 4 4 4',
  arriba: 'M5 15l7-7 7 7',
  atras: 'M15 5l-7 7 7 7',
  adelante: 'M9 5l7 7-7 7',
  descargar: 'M12 4v11M7 11l5 5 5-5M4 20h16',
  quitar: 'M6 6l12 12M18 6L6 18',
  editar: 'M4 20h4L19 9l-4-4L4 16zM13 7l4 4',
  plantillas: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
  menu: 'M4 7h16M4 12h16M4 17h16',
};

export type NombreIcono = keyof typeof TRAZOS;

export const Icono = ({ nombre, lado = 18 }: { nombre: NombreIcono; lado?: number }) => (
  <svg width={lado} height={lado} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ flex: 'none' }}>
    <path d={TRAZOS[nombre]} />
  </svg>
);
