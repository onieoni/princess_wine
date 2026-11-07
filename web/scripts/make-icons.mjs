// 앱 아이콘 PNG를 외부 라이브러리 없이 만든다. 사용법: npm run icons
// 모양은 public/favicon.svg 와 같다 (버건디 배경 + 와인잔).
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { deflateSync } from "node:zlib";

const PUBLIC_DIR = join(dirname(fileURLToPath(import.meta.url)), "..", "public");

const BG = [0x7a, 0x1f, 0x2b];
const GLASS = [0xf6, 0xef, 0xe9];
const WINE = [0xc2, 0x36, 0x4a];

const ellipse = (x, y, cx, cy, rx, ry) => ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1;

// 단위 좌표(0~1)의 점이 무엇인지 돌려준다: "wine" | "glass" | null(배경)
function shapeAt(x, y) {
  if (y >= 0.2 && ellipse(x, y, 0.5, 0.36, 0.2, 0.22)) {
    return y >= 0.38 && ellipse(x, y, 0.5, 0.36, 0.175, 0.195) ? "wine" : "glass";
  }
  if (Math.abs(x - 0.5) <= 0.02 && y >= 0.56 && y <= 0.79) return "glass";
  if (ellipse(x, y, 0.5, 0.79, 0.15, 0.03)) return "glass";
  return null;
}

function insideRoundedSquare(x, y, r) {
  const cx = Math.min(Math.max(x, r), 1 - r);
  const cy = Math.min(Math.max(y, r), 1 - r);
  return (x - cx) ** 2 + (y - cy) ** 2 <= r * r;
}

function render(size, rounded) {
  const SS = 4; // 픽셀당 4x4 표본으로 가장자리를 부드럽게
  const stride = size * 4 + 1;
  const raw = Buffer.alloc(stride * size);
  for (let py = 0; py < size; py++) {
    raw[py * stride] = 0; // PNG 필터: 없음
    for (let px = 0; px < size; px++) {
      let r = 0, g = 0, b = 0, covered = 0;
      for (let sy = 0; sy < SS; sy++) {
        for (let sx = 0; sx < SS; sx++) {
          const x = (px + (sx + 0.5) / SS) / size;
          const y = (py + (sy + 0.5) / SS) / size;
          if (rounded && !insideRoundedSquare(x, y, 0.22)) continue;
          const kind = shapeAt(x, y);
          const c = kind === "wine" ? WINE : kind === "glass" ? GLASS : BG;
          r += c[0]; g += c[1]; b += c[2]; covered++;
        }
      }
      const o = py * stride + 1 + px * 4;
      raw[o] = covered ? Math.round(r / covered) : 0;
      raw[o + 1] = covered ? Math.round(g / covered) : 0;
      raw[o + 2] = covered ? Math.round(b / covered) : 0;
      raw[o + 3] = Math.round((covered / (SS * SS)) * 255);
    }
  }
  return encodePng(size, size, raw);
}

const CRC_TABLE = Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});

function crc32(buf) {
  let c = 0xffffffff;
  for (const byte of buf) c = CRC_TABLE[(c ^ byte) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

function pngChunk(type, data) {
  const length = Buffer.alloc(4);
  length.writeUInt32BE(data.length);
  const body = Buffer.concat([Buffer.from(type, "ascii"), data]);
  const crc = Buffer.alloc(4);
  crc.writeUInt32BE(crc32(body));
  return Buffer.concat([length, body, crc]);
}

function encodePng(width, height, raw) {
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8; // 비트 깊이
  ihdr[9] = 6; // RGBA
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    pngChunk("IHDR", ihdr),
    pngChunk("IDAT", deflateSync(raw, { level: 9 })),
    pngChunk("IEND", Buffer.alloc(0)),
  ]);
}

const outputs = [
  ["icons/icon-192.png", 192, true],
  ["icons/icon-512.png", 512, true],
  ["icons/icon-maskable-512.png", 512, false], // 안드로이드가 모양을 잘라 쓰므로 꽉 채움
  ["apple-touch-icon.png", 180, false], // iOS는 투명 영역을 허용하지 않음
];

for (const [path, size, rounded] of outputs) {
  const file = join(PUBLIC_DIR, path);
  mkdirSync(dirname(file), { recursive: true });
  const png = render(size, rounded);
  writeFileSync(file, png);
  console.log(`${path}  ${size}x${size}  ${png.length} bytes`);
}
