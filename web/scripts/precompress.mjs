import fs from 'node:fs/promises';
import path from 'node:path';
import zlib from 'node:zlib';
import { execFileSync } from 'node:child_process';

const DIST_DIR = path.resolve(process.cwd(), 'dist');
const EXTS = new Set(['.glb', '.js', '.css', '.html', '.svg', '.json']);

let hasZstd = false;
try {
  execFileSync('zstd', ['--version'], { stdio: 'ignore' });
  hasZstd = true;
} catch {}

async function walk(dir) {
  const out = [];
  for (const ent of await fs.readdir(dir, { withFileTypes: true })) {
    const p = path.join(dir, ent.name);
    if (ent.isDirectory()) out.push(...(await walk(p)));
    else if (EXTS.has(path.extname(ent.name))) out.push(p);
  }
  return out;
}

const files = await walk(DIST_DIR);
for (const f of files) {
  const raw = await fs.readFile(f);
  if (raw.length < 1024) continue;
  const br = zlib.brotliCompressSync(raw, {
    params: { [zlib.constants.BROTLI_PARAM_QUALITY]: 11 },
  });
  const gz = zlib.gzipSync(raw, { level: 9 });
  await Promise.all([fs.writeFile(f + '.br', br), fs.writeFile(f + '.gz', gz)]);
  if (hasZstd) execFileSync('zstd', ['-19', '-f', '-q', f, '-o', f + '.zst']);
  const rel = path.relative(DIST_DIR, f);
  console.log(`precompress ${rel}: ${(raw.length / 1024).toFixed(0)}K -> br ${(br.length / 1024).toFixed(0)}K | gz ${(gz.length / 1024).toFixed(0)}K`);
}
