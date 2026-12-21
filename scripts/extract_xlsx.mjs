// Extrae las tablas T_* de un .xlsx a CSV, sin dependencias externas (solo Node).
// Uso: node scripts/extract_xlsx.mjs <libro.xlsx> [carpeta_salida]
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { inflateRawSync } from 'node:zlib';
import { pathToFileURL } from 'node:url';

function unzip(buf) {
  let e = buf.length - 22;
  while (e >= 0 && buf.readUInt32LE(e) !== 0x06054b50) e--;
  if (e < 0) throw new Error('El archivo no es un .xlsx válido');
  const n = buf.readUInt16LE(e + 10);
  let p = buf.readUInt32LE(e + 16);
  const out = {};
  for (let i = 0; i < n; i++) {
    const method = buf.readUInt16LE(p + 10), size = buf.readUInt32LE(p + 20);
    const nl = buf.readUInt16LE(p + 28), xl = buf.readUInt16LE(p + 30), cl = buf.readUInt16LE(p + 32);
    const off = buf.readUInt32LE(p + 42), name = buf.toString('utf8', p + 46, p + 46 + nl);
    const start = off + 30 + buf.readUInt16LE(off + 26) + buf.readUInt16LE(off + 28);
    const raw = buf.subarray(start, start + size);
    out[name] = () => (method ? inflateRawSync(raw) : raw).toString('utf8');
    p += 46 + nl + xl + cl;
  }
  return out;
}
const dec = s => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;/g, "'")
  .replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCodePoint(parseInt(h, 16))).replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(+d)).replace(/&amp;/g, '&');
const attr = (s, k) => { const m = s.match(new RegExp(`(?:^|\\s)${k}="([^"]*)"`)); return m ? dec(m[1]) : undefined; };
const colNum = r => [...r.replace(/\d/g, '')].reduce((a, c) => a * 26 + c.charCodeAt(0) - 64, 0);
const texts = s => [...s.matchAll(/<(?:\w+:)?t(?:\s[^>]*)?>([\s\S]*?)<\/(?:\w+:)?t>/g)].map(m => dec(m[1])).join('');

export function readWorkbook(path) {
  const z = unzip(readFileSync(path));
  const rels = f => Object.fromEntries([...(z[f]?.() ?? '').matchAll(/<(?:\w+:)?Relationship\s([^>]*)/g)].map(m => [attr(m[1], 'Id'), attr(m[1], 'Target').replace(/^\/?(xl\/)?/, '').replace(/^\.\.\//, '')]));
  const ss = z['xl/sharedStrings.xml'] ? [...z['xl/sharedStrings.xml']().matchAll(/<(?:\w+:)?si>([\s\S]*?)<\/(?:\w+:)?si>/g)].map(m => texts(m[1])) : [];
  const wr = rels('xl/_rels/workbook.xml.rels');
  return [...z['xl/workbook.xml']().matchAll(/<(?:\w+:)?sheet\s([^>]*)/g)].map(m => {
    const file = wr[attr(m[1], 'r:id')], xml = z['xl/' + file](), cells = [];
    for (const c of xml.matchAll(/<(?:\w+:)?c\s([^>]*?)(?:\/>|>([\s\S]*?)<\/(?:\w+:)?c>)/g)) {
      const ref = attr(c[1], 'r'), t = attr(c[1], 't'), body = c[2] ?? '';
      const v = body.match(/<(?:\w+:)?v(?:\s[^>]*)?>([\s\S]*?)<\/(?:\w+:)?v>/)?.[1];
      const f = /<(?:\w+:)?f[\s>]/.test(body);
      let val = t === 'inlineStr' ? texts(body) : v === undefined ? null : t === 's' ? ss[+v] : t === 'str' || t === 'e' || t === 'd' ? dec(v) : t === 'b' ? v === '1' : +v;
      const r = +ref.replace(/\D/g, '');
      (cells[r] ??= [])[colNum(ref)] = val; if (f) (cells.formulas ??= []).push(ref); if (t === 'e') (cells.errors ??= []).push(ref);
    }
    const srel = rels(file.replace('worksheets/', 'xl/worksheets/_rels/') + '.rels');
    const tables = Object.values(srel).filter(x => x.startsWith('tables/')).map(x => {
      const tx = z['xl/' + x](), head = tx.match(/<(?:\w+:)?table\s([^>]*)/)[1];
      const [a, b] = attr(head, 'ref').split(':'), num = s => +s.replace(/\D/g, '');
      const c0 = colNum(a), cols = [];
      for (let c = c0; c <= colNum(b); c++) cols.push(cells[num(a)][c]);
      const rows = [];
      for (let r = num(a) + 1; r <= num(b); r++) rows.push(Object.fromEntries(cols.map((k, i) => [k, cells[r]?.[c0 + i] ?? null])));
      return { name: attr(head, 'displayName') ?? attr(head, 'name'), ref: attr(head, 'ref'), cols, rows };
    });
    return { name: attr(m[1], 'name'), cells, tables };
  });
}
const q = v => v === null ? '' : /[",\n\r]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v);
if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const [, , src, out = 'data/csv'] = process.argv;
  if (!src) { console.error('Uso: node scripts/extract_xlsx.mjs <libro.xlsx> [salida]'); process.exit(1); }
  mkdirSync(out, { recursive: true });
  for (const s of readWorkbook(src)) for (const t of s.tables) {
    writeFileSync(`${out}/${t.name}.csv`, '\ufeff' + [t.cols, ...t.rows.map(r => t.cols.map(c => r[c]))].map(r => r.map(q).join(',')).join('\r\n') + '\r\n');
    console.log(`${t.name}\t${t.rows.length} filas`);
  }
}
