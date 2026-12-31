// Masks of the main colours of pictures with several rules for fringes, for fringes.py: node fringes.mjs <folder with <name>.rgba and list.json>
import { readFileSync, writeFileSync } from 'node:fs';
import { countColors, mainColors, pixelsOf, shareOf, withoutFringes } from '../../src/web/lib/color-stats.js';

const dir = process.argv[2], list = JSON.parse(readFileSync(`${dir}/list.json`, 'utf8')), out = [];
for (const { name, width, height, rules } of list) {
  const px = { data: new Uint8ClampedArray(readFileSync(`${dir}/${name}.rgba`)), width, height }, start = performance.now();
  const colors = countColors(px), main = mainColors(colors), counted = performance.now() - start;
  const found = main.list.map((m, k) => {
    const mask = pixelsOf(px, colors, Uint8Array.from(main.of, (o) => Number(o === k)));
    const kept = rules.map(({ thick, least }, r) => {
      const clean = withoutFringes(mask, width, height, { thick, least });
      writeFileSync(`${dir}/${name}-${k}-${r}.mask`, clean);
      return shareOf(px, colors, clean);
    });
    return { rgb: m.rgb, share: m.share, kept };
  });
  out.push({ name, ms: [counted, (performance.now() - start - counted) / main.list.length / rules.length], main: found });
}
writeFileSync(`${dir}/found.json`, JSON.stringify(out));
