/** Nombre y logo aprobados el 2026-12-20. «Armadura»: una A unida a otra al revés, con el tablón del andamio. El ícono de la pestaña es public/icono.svg. */
export const NOMBRE = 'andamio';

export const Marca = ({ lado = 28 }: { lado?: number }) => (
  <span className="marca-nombre" style={{ fontSize: lado * .72 }}>
    <svg width={lado} height={lado} viewBox="0 0 48 48" aria-hidden="true">
      <path d="M3 43 15.5 6 32.5 42 45 5" fill="none" stroke="currentColor" strokeWidth="7.5" strokeLinejoin="bevel" />
      <path d="M0 21H48V27.5H0Z" fill="var(--acento)" />
    </svg>
    {NOMBRE}
  </span>
);
