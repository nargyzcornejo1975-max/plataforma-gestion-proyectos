const entero = new Intl.NumberFormat('es-MX');
export const numero = (n: number) => entero.format(n);
export const porcentaje = (x: number | null, decimales = 0) => x === null || !Number.isFinite(x) ? 'No disponible' : (x * 100).toFixed(decimales) + '%';
const largo = new Intl.DateTimeFormat('es', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });
const deMes = new Intl.DateTimeFormat('es', { month: 'long', year: 'numeric', timeZone: 'UTC' });
const mayuscula = (t: string) => t[0]!.toUpperCase() + t.slice(1);
/** «Lunes 5 de julio». La fecha ya viene en el día del lugar; leerla en UTC evita que el equipo la corra. */
export const diaEnPalabras = (dia: string) => mayuscula(largo.format(new Date(dia + 'T00:00:00Z')).replace(',', ''));
/** «Julio de 2027». */
export const mesEnPalabras = (mes: string) => mayuscula(deMes.format(new Date(mes + '-01T00:00:00Z')));
const deInstante = new Intl.DateTimeFormat('es', { dateStyle: 'medium', timeStyle: 'short' });
/** Un instante, en la hora de este equipo. */
export const fechaYHora = (iso: string) => deInstante.format(new Date(iso));
/** Importe corto para tarjetas y gráficas. Por debajo de un millón se escribe completo. */
export const millones = (n: number) => Math.abs(n) < 1e6 ? numero(Math.round(n)) : (n / 1e6).toFixed(1) + ' M';
export const valor = (v: string | number | null) => v === null ? 'Sin dato' : typeof v === 'number' ? numero(v) : v;
