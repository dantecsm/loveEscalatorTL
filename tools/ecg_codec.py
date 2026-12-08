"""ECG (ZFC) codec for Love Escalator opening screens.

Reverse-engineered from the EQAP32.EXE decoder at VA 0x17270.
All Huffman tables and run-offset constants below are static data extracted
from EQAP32.EXE (the image is a flat 32-bit Watcom LE; file offset == VA).

File layout
-----------
0x00  5a 46 43 1a          magic "ZFC\\x1a"
0x04  uint16 width         (640)
0x06  uint16 height        (400)
0x08  48 bytes palette     16 RGB triplets, bytes 0..255
0x38  bit stream

Bit stream
----------
32-bit big-endian words, bits consumed MSB first (no per-word padding).

Seed: four pixels, each = flag bit (+ Huffman literal if flag=1), with
predictions 0, prev, prev, pixel0.  The four bytes form one dword which fills
the 64 KB ring at [0, 0x2800).

Groups: 200 units x 320 groups.  Per group a dispatch bit:
  0 = literal group: four pixels, each flag bit (+ literal if flag=1)
  1 = run op: dword length (Huffman, escape for large) + color code; the
      ring offset comes from the color table and the group copies that many
      dwords from ring[di+offset] to ring[di] (16-bit addressing, wraps).

Literal coding uses a move-to-front table: row p = prediction>>4 holds the
16 possible values 16*((p+j)&15); a literal picks position m (= 16-code) and
rotates that entry to the end of the row.  Value byte = color_index << 4.

Output is the 256000-byte intermediate image in decode order.  Screen pixel
(x, y) maps to image index 1280*(y>>1) + 2*x + (y&1) (two scanlines of a unit
are interleaved byte-wise).  The engine later spreads each byte into four
EGA bitplanes B, R, G, E (nibble bit 0..3).
"""

import struct
import sys

MAGIC = b'ZFC\x1a'
PAL_OFF = 8
PAL_SIZE = 48
STREAM_OFF = 0x38
RING = 0x10000
FILL = 0x2800
W, H = 640, 400

# Huffman tables (EQAP32.EXE VA 0x21da8 / 0x21dc4 / 0x21e0c).
LIT_TBL = bytes.fromhex(
    'ff02fe04fd06080afcfb0c0efaf91012f8f71416f6f5181af4f3f2f1')
LEN_TBL = bytes.fromhex(
    '0204fffe060afd08fcfb0c10fa0ef9f8121a1416f7f6f518f4f31c261e20f2f1'
    '2224f0efeeed28322a2ceceb2e30eae9e8e7343a3638e6e5e4e33c423e40e2e1'
    'e0df4446dedddc00')
COL_TBL = bytes.fromhex(
    '02080406808182830a180c120e1084858687141688898a8b1a241c1e8c8d2022'
    '8e8f9091262c282a929394952e30969798999a00')

# Run-offset table (27 entries, EQAP32.EXE VA 0x21e40, each first*4 + second*0x500).
RUN_OFFSETS = [-4, -1276, -1280, -1284, -32, -1268, -1272, -1288, -1292,
               -2556, -2560, -2564, -5120, -10240, -8, -16, -1264, -1296,
               -2548, -2572, -3832, -3836, -3844, -3848, -5116, -5124, -1300]

LIT_CODES = {
    -1: '0', -2: '10', -3: '110', -4: '11100', -5: '11101', -6: '111100',
    -7: '111101', -8: '1111100', -9: '1111101', -10: '11111100',
    -11: '11111101', -12: '111111100', -13: '111111101', -14: '111111110',
    -15: '111111111',
}


def literal_codes(table=LIT_TBL):
    """Enumerate bit paths for every leaf of a Huffman table."""
    codes = {}

    def walk(state, path):
        for bit in (0, 1):
            v = table[state + bit]
            if v >= 128:
                codes.setdefault(v - 256, path + str(bit))
            elif v != 0:
                walk(v, path + str(bit))

    walk(0, '')
    return codes


assert literal_codes() == LIT_CODES


class BitReader:
    def __init__(self, data, pos=0):
        self.data = data
        self.pos = pos

    def bit(self):
        i = self.pos
        self.pos = i + 1
        return (self.data[i >> 3] >> (7 - (i & 7))) & 1

    def symbol(self, table):
        state = 0
        while True:
            v = table[state + self.bit()]
            if v >= 128:
                return v - 256
            if v == 0:
                return 0
            state = v


class BitWriter:
    def __init__(self):
        self.words = []
        self.cur = 0
        self.n = 0

    def bit(self, b):
        self.cur = (self.cur << 1) | (b & 1)
        self.n += 1
        if self.n == 32:
            self.words.append(self.cur)
            self.cur = self.n = 0

    def bits(self, s):
        for ch in s:
            self.bit(int(ch))

    def finish(self):
        if self.n:
            self.words.append(self.cur << (32 - self.n))
            self.cur = self.n = 0
        return b''.join(w.to_bytes(4, 'big') for w in self.words)


class EcgDecoder:
    def __init__(self, data):
        if data[:4] != MAGIC:
            raise ValueError('not an ECG file')
        self.width, self.height = struct.unpack_from('<HH', data, 4)
        self.palette = data[PAL_OFF:PAL_OFF + PAL_SIZE]
        self.br = BitReader(data[STREAM_OFF:])
        # Hardware view at 0x1754b0: bytes 0..255, with the 16x16 T rows
        # written over 0xF0..0x1EF.  Only the T rows are ever addressed.
        self.mtf = bytearray(0x1F0)
        for p in range(16):
            for j in range(16):
                self.mtf[0xF0 + 16 * p + j] = 16 * ((p + j) & 15)
        self.ring = bytearray(RING)

    def _literal(self, pred):
        leaf = self.br.symbol(LIT_TBL)
        idx = pred + 0xF0 + (16 + leaf)
        val = self.mtf[idx]
        count = -leaf - 1
        if count:
            self.mtf[idx:idx + count] = self.mtf[idx + 1:idx + 1 + count]
            self.mtf[idx + count] = val
        return val

    def _run_length(self):
        sym = self.br.symbol(LEN_TBL)
        if sym < 0:
            return -sym
        n = 1
        while self.br.bit() == 1:
            n += 1
        v = 1
        for _ in range(n + 2):
            v = v * 2 + self.br.bit()
        return v + 29

    def _run_offset(self):
        leaf = self.br.symbol(COL_TBL)
        if leaf == 0:
            return 0
        return RUN_OFFSETS[(leaf & 0xFF) - 0x80]

    def _ring_dword(self, off):
        off &= 0xFFFF
        if off <= 0xFFFC:
            return bytes(self.ring[off:off + 4])
        return bytes(self.ring[off:]) + bytes(self.ring[:off + 4 - RING])

    def _copy(self, offset, length):
        di = self.di
        si = (di + offset) & 0xFFFF
        for _ in range(length):
            v = self._ring_dword(si)
            self.ring[di:di + 4] = v
            self.out += v
            di = (di + 4) & 0xFFFF
            si = (si + 4) & 0xFFFF
        self.di = di

    def decode(self):
        br = self.br
        out = bytearray()
        chain = []
        pred = 0
        for i in range(4):
            if i == 3:
                pred = chain[0]
            val = self._literal(pred) if br.bit() else pred
            chain.append(val)
            pred = val
        self.ring[0:FILL] = bytes(chain) * (FILL // 4)
        self.out = out
        self.di = FILL
        last_offset = 0
        total = self.width * self.height
        while len(out) < total:
            if br.bit():
                length = self._run_length()
                offset = self._run_offset()
                if offset == last_offset:
                    offset = RUN_OFFSETS[-1]
                last_offset = offset
                self._copy(offset, length)
                continue
            di = self.di
            c = self._ring_dword(di - 0x500)
            p = self._ring_dword(di - 4)
            raw = p[0] | (p[1] << 8) | (p[2] << 16) | (p[3] << 24)
            last_offset = ((raw >> 16) | (raw << 16)) & 0xFFFFFFFF
            group = bytearray(4)
            for i in range(4):
                if i == 0:
                    pr = c[0] if c[1] == c[0] else (p[0] if p[2] == p[0] else p[3])
                elif i == 1:
                    pr = p[1] if p[3] == p[1] else (c[1] if group[0] == c[1] else p[2])
                elif i == 2:
                    pr = c[2] if c[3] == c[2] else (group[0] if p[2] == group[0] else group[1])
                else:
                    pr = group[2] if c[3] == group[2] else group[1]
                group[i] = self._literal(pr) if br.bit() else pr
            self.ring[di:di + 4] = group
            out += group
            self.di = (di + 4) & 0xFFFF
        return bytes(out)


def decode_ecg(data):
    """Decode an ECG file to the 256000-byte intermediate image."""
    return EcgDecoder(data).decode()


class EcgEncoder:
    """Literal-group-only encoder (no run ops); output is ~1.7% larger than
    the original compressor's but decodes identically on the engine."""

    def __init__(self):
        self.bw = BitWriter()
        self.codes = LIT_CODES
        self.t = bytearray(256)
        for p in range(16):
            for j in range(16):
                self.t[16 * p + j] = 16 * ((p + j) & 15)
        self.ring = bytearray(RING)

    def _literal(self, pred, target):
        p = pred >> 4
        m = next(m for m in range(1, 16) if self.t[16 * p + m] == target)
        self.bw.bit(1)
        self.bw.bits(self.codes[m - 16])
        row = self.t[16 * p:16 * p + 16]
        self.t[16 * p + m:16 * p + 15] = row[m + 1:16]
        self.t[16 * p + 15] = target

    def _rd(self, off):
        off &= 0xFFFF
        if off <= 0xFFFC:
            return bytes(self.ring[off:off + 4])
        return bytes(self.ring[off:]) + bytes(self.ring[:off + 4 - RING])

    def encode(self, image, width=W, height=H):
        img = bytes(image)
        if len(img) != width * height:
            raise ValueError('image size mismatch')
        first = img[0]
        if first == 0:
            self.bw.bit(0)
        else:
            self._literal(0, first)
        self.bw.bit(0)
        self.bw.bit(0)
        self.bw.bit(0)
        self.ring[0:FILL] = bytes([first]) * FILL
        di = FILL
        idx = 0
        for _ in range(height // 2):
            for _ in range(width // 2):
                c = self._rd(di - 0x500)
                p = self._rd(di - 4)
                g = img[idx:idx + 4]
                idx += 4
                preds = (
                    c[0] if c[1] == c[0] else (p[0] if p[2] == p[0] else p[3]),
                    p[1] if p[3] == p[1] else (c[1] if g[0] == c[1] else p[2]),
                    c[2] if c[3] == c[2] else (g[0] if p[2] == g[0] else g[1]),
                    g[2] if c[3] == g[2] else g[1],
                )
                self.bw.bit(0)
                for i in range(4):
                    if preds[i] == g[i]:
                        self.bw.bit(0)
                    else:
                        self._literal(preds[i], g[i])
                self.ring[di:di + 4] = g
                di = (di + 4) & 0xFFFF
        return self.bw.finish()


def encode_ecg(image, template, width=W, height=H):
    """Encode an image, reusing header and palette from a template ECG."""
    header = bytearray(template[:STREAM_OFF])
    header[0:4] = MAGIC
    struct.pack_into('<HH', header, 4, width, height)
    return bytes(header) + EcgEncoder().encode(image, width, height)


def _table_paths(table, zero_leaf=False):
    """Bit path for every reachable leaf; v==0 becomes the zero_leaf symbol."""
    paths = {}

    def walk(state, path):
        for bit in (0, 1):
            v = table[state + bit]
            if v >= 128:
                paths[v - 256] = path + str(bit)
            elif v == 0:
                if zero_leaf:
                    paths[0] = path + str(bit)
            else:
                walk(v, path + str(bit))

    walk(0, '')
    return paths


LEN_PATHS = _table_paths(LEN_TBL, zero_leaf=True)   # keys -1..-36 and 0 (escape)
COL_PATHS = _table_paths(COL_TBL, zero_leaf=True)   # keys -128..-103 and 0
assert len([k for k in LEN_PATHS if k < 0]) == 36
# 26 offset leaves; RUN_OFFSETS[26] (-1300) is only the decoder's repeat
# redirect target and has no leaf of its own.
RUN_OFFSETS_ENC = RUN_OFFSETS[:26]
assert all((i - 128) in COL_PATHS for i in range(len(RUN_OFFSETS_ENC)))
OFF_SYM = {off: i - 128 for i, off in enumerate(RUN_OFFSETS_ENC)}


class RunEcgEncoder(EcgEncoder):
    """Encoder with run ops; byte size is comparable to the original
    compressor.  Streams stay within the engine's decoder semantics:
    consecutive runs never reuse the same offset (the decoder would
    redirect it to RUN_OFFSETS[-1]), and every run is trimmed to the
    remaining output so the stream ends exactly at 256000 bytes."""

    def __init__(self, min_run=2, margin=0):
        super().__init__()
        self.min_run = min_run
        self.margin = margin

    def _len_bits(self, length):
        if -length in LEN_PATHS:
            return LEN_PATHS[-length]
        v = length - 29                    # escape: v >= 37-29 = 8
        k = v.bit_length() - 4             # v in [2^(k+3), 2^(k+4)-1]
        # escape = Huffman path to the 0x00 leaf, then k ones, a zero, and
        # the (k+3)-bit payload; the decoder counts n ones (n starts at 1)
        return LEN_PATHS[0] + '1' * k + '0' + format(v - (1 << (k + 3)), '0%db' % (k + 3))

    def _lits_cost(self, img, k, count):
        """Exact bit cost of `count` literal groups starting at dword k,
        simulated on a copy of the MTF table."""
        t = bytearray(self.t)
        cost = 0
        for j in range(count):
            dd = k + j
            c = img[4 * (dd - 320):4 * (dd - 320) + 4] if dd >= 320 else img[0:4]
            p = img[4 * (dd - 1):4 * (dd - 1) + 4] if dd >= 1 else img[0:4]
            g = img[4 * dd:4 * dd + 4]
            preds = (
                c[0] if c[1] == c[0] else (p[0] if p[2] == p[0] else p[3]),
                p[1] if p[3] == p[1] else (c[1] if g[0] == c[1] else p[2]),
                c[2] if c[3] == c[2] else (g[0] if p[2] == g[0] else g[1]),
                g[2] if c[3] == g[2] else g[1],
            )
            cost += 1
            for i in range(4):
                if preds[i] == g[i]:
                    cost += 1
                    continue
                pp = preds[i] >> 4
                m = next(m for m in range(1, 16) if t[16 * pp + m] == g[i])
                cost += 1 + len(self.codes[m - 16])
                row = t[16 * pp:16 * pp + 16]
                t[16 * pp + m:16 * pp + 15] = row[m + 1:16]
                t[16 * pp + 15] = g[i]
        return cost

    def _match_len(self, img, k, x, total):
        """Longest run length at dword position k with ring offset x.
        Source dword index is k+j+(x>>2); negative indices read the fill
        region (img[0:4] repeated)."""
        d = x >> 2
        limit = total - k
        length = 0
        while length < limit:
            j = k + length
            src = j + d
            if src >= 0:
                step = min(limit - length, 512)
                if step >= 8 and img[4 * j:4 * (j + step)] == img[4 * src:4 * (src + step)]:
                    length += step
                    continue
                exp = img[4 * src:4 * src + 4]
            else:
                exp = img[0:4]
            if exp != img[4 * j:4 * j + 4]:
                break
            length += 1
        return length

    def _copy_ring(self, img, k, di, x, length):
        for j in range(length):
            src = k + j + (x >> 2)
            v = img[4 * src:4 * src + 4] if src >= 0 else img[0:4]
            p = (di + 4 * j) & 0xFFFF
            self.ring[p:p + 4] = v

    def _emit_group(self, img, idx, di):
        c = self._rd(di - 0x500)
        p = self._rd(di - 4)
        g = img[idx:idx + 4]
        preds = (
            c[0] if c[1] == c[0] else (p[0] if p[2] == p[0] else p[3]),
            p[1] if p[3] == p[1] else (c[1] if g[0] == c[1] else p[2]),
            c[2] if c[3] == c[2] else (g[0] if p[2] == g[0] else g[1]),
            g[2] if c[3] == g[2] else g[1],
        )
        self.bw.bit(0)
        for i in range(4):
            if preds[i] == g[i]:
                self.bw.bit(0)
            else:
                self._literal(preds[i], g[i])
        self.ring[di:di + 4] = g

    def encode_slim(self, image, width=W, height=H):
        img = bytes(image)
        if len(img) != width * height:
            raise ValueError('image size mismatch')
        total = (width * height) // 4
        # seed pixels: predictions are 0, prev, prev, chain[0] — emit
        # predict/literal bits exactly as the decoder consumes them
        for i in range(4):
            pred = 0 if i == 0 else (img[0] if i == 3 else img[i - 1])
            if img[i] == pred:
                self.bw.bit(0)
            else:
                self._literal(pred, img[i])
        self.ring[0:FILL] = img[0:4] * (FILL // 4)
        di = FILL
        k = 0
        last_run_off = None
        while k < total:
            best_cost, best_len, best_off = None, 0, None
            for x in RUN_OFFSETS_ENC:
                if x == last_run_off:
                    continue
                length = self._match_len(img, k, x, total)
                if length < 1:
                    continue
                cost = 1 + len(self._len_bits(length)) + len(COL_PATHS[OFF_SYM[x]])
                if best_cost is None or cost / length < best_cost / best_len:
                    best_cost, best_len, best_off = cost, length, x
            lit_cost = self._lits_cost(img, k, best_len if best_len else 1)
            take_run = best_off is not None and best_cost < lit_cost + self.margin
            if take_run and k + 1 < total and best_len < 4096:
                # lazy matching: if a clearly better run starts at k+1,
                # emit one literal group first
                lz_cost, lz_len = None, 0
                for x in RUN_OFFSETS_ENC:
                    l2 = self._match_len(img, k + 1, x, total)
                    if l2 < 1:
                        continue
                    c2 = 1 + len(self._len_bits(l2)) + len(COL_PATHS[OFF_SYM[x]])
                    if lz_cost is None or c2 / l2 < lz_cost / lz_len:
                        lz_cost, lz_len = c2, l2
                if lz_cost is not None:
                    lit1 = self._lits_cost(img, k, 1)
                    if (lit1 + lz_cost) / (lz_len + 1) < best_cost / best_len - 1e-6:
                        take_run = False
            if take_run:
                self.bw.bit(1)
                self.bw.bits(self._len_bits(best_len))
                self.bw.bits(COL_PATHS[OFF_SYM[best_off]])
                self._copy_ring(img, k, di, best_off, best_len)
                di = (di + 4 * best_len) & 0xFFFF
                k += best_len
                last_run_off = best_off
            else:
                self._emit_group(img, 4 * k, di)
                di = (di + 4) & 0xFFFF
                k += 1
                last_run_off = None   # after a literal group any offset is legal
        return self.bw.finish()


def encode_ecg_slim(image, template, width=W, height=H):
    """Run-op encode; caller pads the result to the target file size."""
    header = bytearray(template[:STREAM_OFF])
    header[0:4] = MAGIC
    struct.pack_into('<HH', header, 4, width, height)
    return bytes(header) + RunEcgEncoder().encode_slim(image, width, height)


def image_index(x, y, width=W):
    """Screen pixel (x, y) -> index in the 256000-byte image."""
    return 1280 * (y >> 1) + 2 * x + (y & 1)


def image_to_screen(image, width=W, height=H):
    """Return rows of color indices (image >> 4) in screen order."""
    perm = [image_index(x, y, width) for y in range(height) for x in range(width)]
    return bytes(image[i] >> 4 for i in perm)


def screen_to_image(screen, width=W, height=H):
    """Inverse of image_to_screen; screen holds color indices 0..15."""
    img = bytearray(width * height)
    k = 0
    for y in range(height):
        for x in range(width):
            img[image_index(x, y, width)] = screen[k] << 4
            k += 1
    return bytes(img)


def main(argv):
    import pathlib
    if len(argv) == 4 and argv[1] == 'decode':
        data = pathlib.Path(argv[2]).read_bytes()
        pathlib.Path(argv[3]).write_bytes(decode_ecg(data))
        print('decoded', argv[2], '->', argv[3])
    elif len(argv) == 5 and argv[1] == 'encode':
        image = pathlib.Path(argv[2]).read_bytes()
        template = pathlib.Path(argv[3]).read_bytes()
        pathlib.Path(argv[4]).write_bytes(encode_ecg(image, template))
        print('encoded', argv[2], '->', argv[4])
    elif len(argv) == 5 and argv[1] == 'encodeslim':
        image = pathlib.Path(argv[2]).read_bytes()
        template = pathlib.Path(argv[3]).read_bytes()
        pathlib.Path(argv[4]).write_bytes(encode_ecg_slim(image, template))
        print('encoded(slim)', argv[2], '->', argv[4])
    else:
        print(__doc__)
        print('usage: ecg_codec.py decode <in.ecg> <out.bin>')
        print('       ecg_codec.py encode <in.bin> <template.ecg> <out.ecg>')
        print('       ecg_codec.py encodeslim <in.bin> <template.ecg> <out.ecg>')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
