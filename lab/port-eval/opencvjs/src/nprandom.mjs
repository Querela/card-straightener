// NumPy's default_rng(seed).choice(n, size, replace=False), bit-exact (plan 13).
//
// signals.background_probability subsamples the border ring with it, and the k-means result
// (so the foreground probability) depends on which samples were drawn. A port must reproduce
// NumPy's SeedSequence -> PCG64 (XSL-RR 128/64) -> Generator.choice exactly, or change the
// Python to a sampler that is easy to port. See numpy/random/bit_generator.pyx (SeedSequence),
// numpy/random/src/pcg64 and numpy/random/_generator.pyx (choice, _shuffle_int).

const M32 = 0xffffffffn;
const M64 = (1n << 64n) - 1n;
const M128 = (1n << 128n) - 1n;
const PCG_MULT = (2549297995355413924n << 64n) + 4865540595714422341n;

const INIT_A = 0x43b0d7e5n, MULT_A = 0x931e8875n, INIT_B = 0x8b51f9ddn, MULT_B = 0x58f38dedn;
const MIX_MULT_L = 0xca01f9ddn, MIX_MULT_R = 0x4973f715n, XSHIFT = 16n, POOL = 4;

/** SeedSequence(entropy).generate_state(nWords, uint32) for a small non-negative integer seed. */
export function seedSequenceState(seed, nWords) {
  let entropy = [];
  for (let s = BigInt(seed); ; s >>= 32n) {
    entropy.push(s & M32);
    if (s >> 32n === 0n) break;
  }
  const hc = { v: INIT_A };
  const hashmix = (value) => {
    value = (value ^ hc.v) & M32;
    hc.v = (hc.v * MULT_A) & M32;
    value = (value * hc.v) & M32;
    return (value ^ (value >> XSHIFT)) & M32;
  };
  const mix = (x, y) => {
    let r = (MIX_MULT_L * x - MIX_MULT_R * y) & M32;
    return (r ^ (r >> XSHIFT)) & M32;
  };
  const pool = [];
  for (let i = 0; i < POOL; i++) pool.push(hashmix(i < entropy.length ? entropy[i] : 0n));
  for (let s = 0; s < POOL; s++) for (let d = 0; d < POOL; d++) if (s !== d) pool[d] = mix(pool[d], hashmix(pool[s]));
  for (let s = POOL; s < entropy.length; s++) for (let d = 0; d < POOL; d++) pool[d] = mix(pool[d], hashmix(entropy[s]));
  let h = INIT_B;
  const out = [];
  for (let i = 0; i < nWords; i++) {
    let v = pool[i % POOL] ^ h;
    h = (h * MULT_B) & M32;
    v = (v * h) & M32;
    out.push((v ^ (v >> XSHIFT)) & M32);
  }
  return out;
}

/** numpy.random.PCG64(seed) with next64/next32 as numpy's bit generator does them. */
export class PCG64 {
  constructor(seed) {
    const w = seedSequenceState(seed, 8); // generate_state(4, uint64), little-endian words
    const u64 = (i) => w[2 * i] | (w[2 * i + 1] << 32n);
    const initstate = (u64(0) << 64n) | u64(1); // PCG_128BIT_CONSTANT(seed[0], seed[1]): seed[0] high
    const initseq = (u64(2) << 64n) | u64(3);
    this.inc = ((initseq << 1n) | 1n) & M128;
    this.state = 0n;
    this.step();
    this.state = (this.state + initstate) & M128;
    this.step();
    this.buffered = null;
  }
  step() {
    this.state = (this.state * PCG_MULT + this.inc) & M128;
  }
  next64() {
    this.step();
    const hi = this.state >> 64n;
    const x = (hi ^ (this.state & M64)) & M64;
    const rot = hi >> 58n;
    return ((x >> rot) | (x << ((64n - rot) & 63n))) & M64;
  }
  next32() {
    if (this.buffered !== null) {
      const v = this.buffered;
      this.buffered = null;
      return v;
    }
    const n = this.next64();
    this.buffered = n >> 32n;
    return n & M32;
  }
  /**
   * random_bounded_uint64(0, max, use_masked=false) for max < 2^32: Lemire's method. This is what
   * Generator.choice's shuffle uses (permutation/shuffle use `interval` instead).
   */
  lemire(max) {
    if (max === 0) return 0;
    if (max >= 0xffffffff) throw new Error('only 32-bit ranges are ported');
    const excl = BigInt(max) + 1n;
    let m = this.next32() * excl;
    let leftover = m & M32;
    if (leftover < excl) {
      const threshold = (M32 - BigInt(max)) % excl;
      while (leftover < threshold) {
        m = this.next32() * excl;
        leftover = m & M32;
      }
    }
    return Number(m >> 32n);
  }
  /** random_interval: uniform integer in [0, max] by masked rejection (Generator.permutation, shuffle). */
  interval(max) {
    if (max === 0) return 0;
    let mask = BigInt(max);
    for (const s of [1n, 2n, 4n, 8n, 16n, 32n]) mask |= mask >> s;
    const big = BigInt(max);
    let v;
    if (max <= 0xffffffff) {
      do v = this.next32() & mask; while (v > big);
    } else {
      do v = this.next64() & mask; while (v > big);
    }
    return Number(v);
  }
}

/** default_rng(seed).choice(pop, size, replace=False) (shuffle=True), as an Int32Array of indices. */
export function choiceWithoutReplacement(seed, pop, size) {
  if (!(pop > 10000 && size > Math.floor(pop / 50))) {
    throw new Error('only NumPy\'s tail-shuffle branch is ported (pop > 10000 and size > pop // 50)');
  }
  const rng = new PCG64(seed);
  const idx = new Int32Array(pop);
  for (let i = 0; i < pop; i++) idx[i] = i;
  const first = Math.max(pop - size, 1);
  for (let i = pop - 1; i >= first; i--) {
    const j = rng.lemire(i); // _shuffle_int: random_bounded_uint64, not random_interval
    const t = idx[i];
    idx[i] = idx[j];
    idx[j] = t;
  }
  return idx.slice(pop - size);
}
