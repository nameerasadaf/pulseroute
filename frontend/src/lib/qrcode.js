/**
 * Standards-compliant ISO/IEC 18004 QR Code encoder (Byte mode, UTF-8, ECC Level M).
 * Versions 1-10 (up to 213 UTF-8 bytes) — zero external dependencies.
 * Generates genuine scannable matrices for iOS Camera & Android Google Lens.
 */

const VERSIONS_M = [
  null,
  { v: 1, data: 16, ecPerBlock: 10, blocks: [[1, 16]], align: [] },
  { v: 2, data: 28, ecPerBlock: 16, blocks: [[1, 28]], align: [6, 18] },
  { v: 3, data: 44, ecPerBlock: 26, blocks: [[1, 44]], align: [6, 22] },
  { v: 4, data: 64, ecPerBlock: 18, blocks: [[2, 32]], align: [6, 26] },
  { v: 5, data: 86, ecPerBlock: 24, blocks: [[2, 43]], align: [6, 30] },
  { v: 6, data: 108, ecPerBlock: 16, blocks: [[4, 27]], align: [6, 34] },
  { v: 7, data: 124, ecPerBlock: 18, blocks: [[4, 31]], align: [6, 22, 38] },
  { v: 8, data: 154, ecPerBlock: 22, blocks: [[2, 38], [2, 39]], align: [6, 24, 42] },
  { v: 9, data: 182, ecPerBlock: 22, blocks: [[3, 36], [2, 37]], align: [6, 26, 46] },
  { v: 10, data: 216, ecPerBlock: 26, blocks: [[4, 43], [1, 44]], align: [6, 28, 50] },
];

// GF(256) with primitive polynomial x^8 + x^4 + x^3 + x^2 + 1 (0x11D)
const GF_EXP = new Uint8Array(512);
const GF_LOG = new Uint8Array(256);
(() => {
  let x = 1;
  for (let i = 0; i < 255; i++) {
    GF_EXP[i] = x;
    GF_LOG[x] = i;
    x <<= 1;
    if (x & 0x100) x ^= 0x11d;
  }
  for (let i = 255; i < 512; i++) GF_EXP[i] = GF_EXP[i - 255];
})();

function gfMul(a, b) {
  if (a === 0 || b === 0) return 0;
  return GF_EXP[GF_LOG[a] + GF_LOG[b]];
}

function rsGeneratorPoly(degree) {
  let poly = [1];
  for (let i = 0; i < degree; i++) {
    const next = new Array(poly.length + 1).fill(0);
    const root = GF_EXP[i];
    for (let j = 0; j < poly.length; j++) {
      next[j] ^= poly[j];
      next[j + 1] ^= gfMul(poly[j], root);
    }
    poly = next;
  }
  return poly;
}

function rsComputeEc(data, ecLen) {
  const gen = rsGeneratorPoly(ecLen);
  const rem = new Uint8Array(ecLen);
  for (let i = 0; i < data.length; i++) {
    const factor = data[i] ^ rem[0];
    rem.copyWithin(0, 1);
    rem[ecLen - 1] = 0;
    if (factor !== 0) {
      for (let j = 0; j < ecLen; j++) {
        rem[j] ^= gfMul(gen[j + 1], factor);
      }
    }
  }
  return rem;
}

function bchFormatInfo(mask) {
  // Error correction Level M = 00
  const data = mask & 0x07; // (0b00 << 3) | mask
  let rem = data << 10;
  for (let i = 14; i >= 10; i--) {
    if ((rem >> i) & 1) rem ^= 0x537 << (i - 10);
  }
  return ((data << 10) | rem) ^ 0x5412;
}

function bchVersionInfo(version) {
  let rem = version << 12;
  for (let i = 17; i >= 12; i--) {
    if ((rem >> i) & 1) rem ^= 0x1f25 << (i - 12);
  }
  return (version << 12) | rem;
}

function selectVersion(byteLen) {
  for (let v = 1; v <= 10; v++) {
    const spec = VERSIONS_M[v];
    const ccBits = v >= 10 ? 16 : 8;
    const capBytes = Math.floor((spec.data * 8 - 4 - ccBits) / 8);
    if (byteLen <= capBytes) return spec;
  }
  throw new Error(`QR payload too long (${byteLen} bytes; max 213 bytes).`);
}

function buildCodewords(bytes, spec) {
  const bits = [];
  const pushBits = (val, len) => {
    for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1);
  };
  const ccBits = spec.v >= 10 ? 16 : 8;
  pushBits(0b0100, 4); // Byte mode
  pushBits(bytes.length, ccBits);
  for (let i = 0; i < bytes.length; i++) pushBits(bytes[i], 8);

  const totalDataBits = spec.data * 8;
  const terminator = Math.min(4, totalDataBits - bits.length);
  pushBits(0, terminator);
  while (bits.length % 8 !== 0) bits.push(0);

  const dataCw = new Uint8Array(spec.data);
  const byteCount = bits.length / 8;
  for (let i = 0; i < byteCount; i++) {
    let b = 0;
    for (let j = 0; j < 8; j++) b = (b << 1) | bits[i * 8 + j];
    dataCw[i] = b;
  }
  const pads = [0xec, 0x11];
  for (let i = byteCount; i < spec.data; i++) {
    dataCw[i] = pads[(i - byteCount) % 2];
  }

  // Split into blocks & compute RS EC codewords
  const dataBlocks = [];
  const ecBlocks = [];
  let offset = 0;
  for (const [count, len] of spec.blocks) {
    for (let i = 0; i < count; i++) {
      const blk = dataCw.subarray(offset, offset + len);
      offset += len;
      dataBlocks.push(blk);
      ecBlocks.push(rsComputeEc(blk, spec.ecPerBlock));
    }
  }

  // Interleave data codewords, then EC codewords
  const out = [];
  const maxDataLen = Math.max(...dataBlocks.map((b) => b.length));
  for (let i = 0; i < maxDataLen; i++) {
    for (const blk of dataBlocks) {
      if (i < blk.length) out.push(blk[i]);
    }
  }
  for (let i = 0; i < spec.ecPerBlock; i++) {
    for (const ec of ecBlocks) out.push(ec[i]);
  }
  return out;
}

function createEmptyMatrix(size) {
  const modules = Array.from({ length: size }, () => new Uint8Array(size));
  const isFunc = Array.from({ length: size }, () => new Uint8Array(size));
  return { modules, isFunc };
}

function setFunc(modules, isFunc, r, c, dark) {
  modules[r][c] = dark ? 1 : 0;
  isFunc[r][c] = 1;
}

function drawFinder(modules, isFunc, size, row, col) {
  for (let dr = -1; dr <= 7; dr++) {
    for (let dc = -1; dc <= 7; dc++) {
      const r = row + dr;
      const c = col + dc;
      if (r < 0 || c < 0 || r >= size || c >= size) continue;
      const inOuter = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
      const dark =
        inOuter &&
        (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
      setFunc(modules, isFunc, r, c, dark);
    }
  }
}

function drawAlignment(modules, isFunc, row, col) {
  for (let dr = -2; dr <= 2; dr++) {
    for (let dc = -2; dc <= 2; dc++) {
      const dark = Math.max(Math.abs(dr), Math.abs(dc)) !== 1;
      setFunc(modules, isFunc, row + dr, col + dc, dark);
    }
  }
}

function drawFormatBits(modules, isFunc, size, mask) {
  const bits = bchFormatInfo(mask);
  // Copy 1: around top-left finder
  for (let i = 0; i <= 5; i++) setFunc(modules, isFunc, 8, i, (bits >> (14 - i)) & 1);
  setFunc(modules, isFunc, 8, 7, (bits >> 8) & 1);
  setFunc(modules, isFunc, 8, 8, (bits >> 7) & 1);
  setFunc(modules, isFunc, 7, 8, (bits >> 6) & 1);
  for (let i = 9; i <= 14; i++) setFunc(modules, isFunc, 14 - i, 8, (bits >> (14 - i)) & 1);

  // Copy 2: bottom-left vertical + top-right horizontal
  for (let i = 0; i <= 6; i++) setFunc(modules, isFunc, size - 1 - i, 8, (bits >> (14 - i)) & 1);
  for (let i = 7; i <= 14; i++) setFunc(modules, isFunc, 8, size - 15 + i, (bits >> (14 - i)) & 1);
}

function drawVersionBits(modules, isFunc, size, version) {
  if (version < 7) return;
  const bits = bchVersionInfo(version);
  for (let i = 0; i < 18; i++) {
    const bit = (bits >> i) & 1;
    const a = size - 11 + (i % 3);
    const b = Math.floor(i / 3);
    setFunc(modules, isFunc, b, a, bit);
    setFunc(modules, isFunc, a, b, bit);
  }
}

function maskBit(mask, r, c) {
  switch (mask) {
    case 0: return (r + c) % 2 === 0;
    case 1: return r % 2 === 0;
    case 2: return c % 3 === 0;
    case 3: return (r + c) % 3 === 0;
    case 4: return (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0;
    case 5: return ((r * c) % 2) + ((r * c) % 3) === 0;
    case 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 === 0;
    case 7: return (((r + c) % 2) + ((r * c) % 3)) % 2 === 0;
    default: return false;
  }
}

function penaltyScore(modules, size) {
  let score = 0;
  // Rule 1: runs of 5+ same color in rows & columns
  const countLine = (get) => {
    for (let i = 0; i < size; i++) {
      let run = 1;
      let prev = get(i, 0);
      for (let j = 1; j < size; j++) {
        const cur = get(i, j);
        if (cur === prev) {
          run++;
        } else {
          if (run >= 5) score += run - 2;
          run = 1;
          prev = cur;
        }
      }
      if (run >= 5) score += run - 2;
    }
  };
  countLine((r, c) => modules[r][c]);
  countLine((c, r) => modules[r][c]);

  // Rule 2: 2x2 blocks of same color
  for (let r = 0; r < size - 1; r++) {
    for (let c = 0; c < size - 1; c++) {
      const v = modules[r][c];
      if (v === modules[r][c + 1] && v === modules[r + 1][c] && v === modules[r + 1][c + 1]) {
        score += 3;
      }
    }
  }

  // Rule 3: finder-like 1:1:3:1:1 patterns
  const matchPattern = (arr, start) => {
    const p1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0];
    const p2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1];
    let ok1 = true;
    let ok2 = true;
    for (let k = 0; k < 11; k++) {
      if (arr[start + k] !== p1[k]) ok1 = false;
      if (arr[start + k] !== p2[k]) ok2 = false;
      if (!ok1 && !ok2) return false;
    }
    return true;
  };
  for (let r = 0; r < size; r++) {
    for (let c = 0; c <= size - 11; c++) {
      if (matchPattern(modules[r], c)) score += 40;
    }
  }
  const colBuf = new Uint8Array(size);
  for (let c = 0; c < size; c++) {
    for (let r = 0; r < size; r++) colBuf[r] = modules[r][c];
    for (let r = 0; r <= size - 11; r++) {
      if (matchPattern(colBuf, r)) score += 40;
    }
  }

  // Rule 4: dark module ratio balance
  let dark = 0;
  for (let r = 0; r < size; r++) {
    for (let c = 0; c < size; c++) dark += modules[r][c];
  }
  const pct = (dark * 100) / (size * size);
  const k = Math.floor(Math.abs(pct - 50) / 5);
  score += k * 10;
  return score;
}

/**
 * Encode a UTF-8 string into a scannable QR Code matrix.
 * @param {string} text - URL or opaque token string (<= 213 UTF-8 bytes)
 * @returns {{ version: number, size: number, modules: number[][], mask: number }}
 */
export function encodeQRCode(text) {
  const bytes = new TextEncoder().encode(String(text));
  const spec = selectVersion(bytes.length);
  const size = spec.v * 4 + 17;
  const codewords = buildCodewords(bytes, spec);

  const { modules, isFunc } = createEmptyMatrix(size);

  // Finder patterns + separators
  drawFinder(modules, isFunc, size, 0, 0);
  drawFinder(modules, isFunc, size, 0, size - 7);
  drawFinder(modules, isFunc, size, size - 7, 0);

  // Timing patterns
  for (let i = 8; i < size - 8; i++) {
    const dark = i % 2 === 0;
    if (!isFunc[6][i]) setFunc(modules, isFunc, 6, i, dark);
    if (!isFunc[i][6]) setFunc(modules, isFunc, i, 6, dark);
  }

  // Alignment patterns (skip corners occupied by finders)
  for (const r of spec.align) {
    for (const c of spec.align) {
      if (isFunc[r][c]) continue;
      drawAlignment(modules, isFunc, r, c);
    }
  }

  // Dark module
  setFunc(modules, isFunc, size - 8, 8, true);

  // Reserve format & version areas before zigzag placement
  drawFormatBits(modules, isFunc, size, 0);
  drawVersionBits(modules, isFunc, size, spec.v);

  // Place data + EC bits in standard zigzag order (skipping timing col 6)
  let bitIdx = 0;
  const totalBits = codewords.length * 8;
  let upward = true;
  for (let col = size - 1; col >= 1; col -= 2) {
    if (col === 6) col--;
    for (let step = 0; step < size; step++) {
      const r = upward ? size - 1 - step : step;
      for (let dc = 0; dc < 2; dc++) {
        const c = col - dc;
        if (isFunc[r][c]) continue;
        let bit = 0;
        if (bitIdx < totalBits) {
          bit = (codewords[bitIdx >> 3] >> (7 - (bitIdx & 7))) & 1;
          bitIdx++;
        }
        modules[r][c] = bit;
      }
    }
    upward = !upward;
  }

  // Evaluate all 8 mask patterns and choose minimum penalty
  let bestMask = 0;
  let bestScore = Infinity;
  let bestGrid = null;
  for (let mask = 0; mask < 8; mask++) {
    const cand = modules.map((row) => new Uint8Array(row));
    const candFunc = isFunc.map((row) => new Uint8Array(row));
    for (let r = 0; r < size; r++) {
      for (let c = 0; c < size; c++) {
        if (!candFunc[r][c] && maskBit(mask, r, c)) cand[r][c] ^= 1;
      }
    }
    drawFormatBits(cand, candFunc, size, mask);
    const sc = penaltyScore(cand, size);
    if (sc < bestScore) {
      bestScore = sc;
      bestMask = mask;
      bestGrid = cand;
    }
  }

  return {
    version: spec.v,
    size,
    mask: bestMask,
    modules: bestGrid.map((row) => Array.from(row)),
  };
}

/**
 * Render QR matrix to a compact crisp SVG string with 4-module quiet zone.
 */
export function qrToSvgString(qr, { moduleSize = 8, quietZone = 4, darkColor = '#000000', lightColor = '#FFFFFF' } = {}) {
  const total = (qr.size + quietZone * 2) * moduleSize;
  const rects = [];
  for (let r = 0; r < qr.size; r++) {
    for (let c = 0; c < qr.size; c++) {
      if (qr.modules[r][c]) {
        const x = (c + quietZone) * moduleSize;
        const y = (r + quietZone) * moduleSize;
        rects.push(`<rect x="${x}" y="${y}" width="${moduleSize}" height="${moduleSize}"/>`);
      }
    }
  }
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${total}" width="${total}" height="${total}" shape-rendering="crispEdges" role="img" aria-label="Emergency Health QR Pass">` +
    `<rect width="${total}" height="${total}" fill="${lightColor}"/>` +
    `<g fill="${darkColor}">${rects.join('')}</g>` +
    `</svg>`
  );
}
