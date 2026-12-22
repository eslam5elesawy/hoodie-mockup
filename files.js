// Print-ready files: PNGs tagged 300 DPI, packed in an uncompressed zip
const TABLE = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? n >>> 1 ^ 0xedb88320 : n >>> 1; return n })
const crc = b => { let c = -1; for (const v of b) c = TABLE[(c ^ v) & 255] ^ c >>> 8; return ~c >>> 0 }
export function dpi300(png) { // adds the pHYs chunk right after the header: 300 DPI = 11811 px per metre
  const chunk = new Uint8Array(21), d = new DataView(chunk.buffer); d.setUint32(0, 9); chunk.set([112, 72, 89, 115], 4); d.setUint32(8, 11811); d.setUint32(12, 11811); chunk[16] = 1; d.setUint32(17, crc(chunk.subarray(4, 17)))
  const out = new Uint8Array(png.length + 21); out.set(png.subarray(0, 33)); out.set(chunk, 33); out.set(png.subarray(33), 54); return out
}
export function zip(files) { // [[ascii name, bytes]]
  const parts = [], list = []; let at = 0
  for (const [name, data] of files) { const n = new TextEncoder().encode(name), sum = crc(data)
    const head = (sig, extra) => { const b = new DataView(new ArrayBuffer(extra ? 46 : 30)), o = extra ? 2 : 0; b.setUint32(0, sig, true); if (extra) b.setUint16(4, 20, true); b.setUint16(4 + o, 20, true); b.setUint16(12 + o, 0x21, true); b.setUint32(14 + o, sum, true); b.setUint32(18 + o, data.length, true); b.setUint32(22 + o, data.length, true); b.setUint16(26 + o, n.length, true); if (extra) b.setUint32(42, at, true); return new Uint8Array(b.buffer) }
    list.push(head(0x02014b50, true), n); parts.push(head(0x04034b50), n, data); at += 30 + n.length + data.length }
  const size = list.reduce((s, b) => s + b.length, 0), end = new DataView(new ArrayBuffer(22)); end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true); end.setUint32(12, size, true); end.setUint32(16, at, true)
  return new Blob([...parts, ...list, new Uint8Array(end.buffer)], { type: 'application/zip' })
}
