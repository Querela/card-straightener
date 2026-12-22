// Parity of the JS slice (signals + candidates on opencv.js) with the Python, plan 13.
//
// Reference: lab/port-eval/fixtures/slice-synthetic.json, written by
// lab/port-eval/tests/test_port_fixtures.py (portlab.run_slice). When that test reports the
// fixture as stale, regenerate it (UPDATE_PORT_FIXTURES=1) and make these tests pass again.
// Needs the custom opencv.js build (lab/port-eval/wasm/build_opencvjs.sh); skipped without it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { PNG } from 'pngjs';
import { compareSlice } from '../src/compare.mjs';

const fixtureDir = new URL('../../fixtures/', import.meta.url);
const cvURL = new URL('../../../../dist/port-eval/opencvjs-simd/bin/opencv.js', import.meta.url);
const have = existsSync(fileURLToPath(cvURL));

test('slice matches the Python fixture', { skip: !have && 'custom opencv.js not built' }, async () => {
  const { createDetector } = await import('../src/detector.mjs');
  const ref = JSON.parse(readFileSync(new URL('slice-synthetic.json', fixtureDir), 'utf8'));
  const png = PNG.sync.read(readFileSync(new URL(ref.image, fixtureDir)));
  const det = await createDetector({ cvURL });
  const got = await det.detect({ data: new Uint8Array(png.data), width: png.width, height: png.height }, { stage: 'slice' });
  const problems = compareSlice(ref, got);
  assert.deepEqual(problems, [], problems.join('\n'));
});
