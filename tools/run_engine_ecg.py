"""Run the game's own ECG decoder (EQAP32) on an ECG file, freestanding on Linux.

Builds a tiny i386 harness that maps the unpacked engine at its virtual
addresses, loads the ECG into the engine's slot buffer, calls the decoder at
VA 0x17270 and dumps the 256000-byte intermediate image. Use --verify to
compare the engine output with tools/ecg_codec.decode_ecg (bit-exact check).

Requires: as, ld (binutils, 32-bit). Usage:
    python3 tools/run_engine_ecg.py <file.ecg> [--out raw.bin] [--no-verify]
                                    [--keep]
"""

import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import engine_unpack
from ecg_codec import decode_ecg

ROOT = Path(__file__).resolve().parent.parent
TPLDIR = ROOT / 'tools' / 'engine'


def build_harness(tmp, engine, out, fault):
    stub_bin = tmp / 'stub.bin'
    subprocess.run(['as', '--32', '-o', str(tmp / 'stub.o'), str(TPLDIR / 'stub.S')],
                   check=True)
    subprocess.run(['objcopy', '-O', 'binary', '--only-section=.text',
                    str(tmp / 'stub.o'), str(stub_bin)], check=True)
    src = (TPLDIR / 'harness_raw.S.tmpl').read_text()
    for key, val in (('@ENGINE@', engine), ('@OUT@', out), ('@FAULT@', fault),
                     ('@STUB@', stub_bin)):
        src = src.replace(key, str(val))
    asm = tmp / 'harness.S'
    asm.write_text(src)
    subprocess.run(['as', '--32', '-o', str(tmp / 'harness.o'), str(asm)], check=True)
    exe = tmp / 'harness'
    subprocess.run(['ld', '-m', 'elf_i386', '-o', str(exe),
                    str(tmp / 'harness.o')], check=True)
    return exe


def run_engine(ecg, out, keep=False):
    engine = engine_unpack.ensure()
    tmp = Path(tempfile.mkdtemp(prefix='ecg-engine-'))
    try:
        fault = tmp / 'fault.bin'
        exe = build_harness(tmp, engine, out, fault)
        proc = subprocess.run([str(exe), str(ecg)])
        if proc.returncode != 0:
            if fault.exists():
                raise SystemExit(
                    f'engine crashed (fault dump {fault}, {len(fault.read_bytes())} B)')
            raise SystemExit(f'engine harness exited {proc.returncode}')
        return Path(out).read_bytes()
    finally:
        if keep:
            print(f'temp harness kept at {tmp}')
        else:
            shutil.rmtree(tmp, ignore_errors=True)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args:
        sys.exit(__doc__)
    ecg = Path(args[0])
    out = ROOT / 'build' / 'engine' / f'{ecg.stem}.raw.bin'
    if '--out' in sys.argv:
        out = Path(sys.argv[sys.argv.index('--out') + 1])
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = run_engine(ecg, out, keep='--keep' in sys.argv)
    print(f'engine output: {out} ({len(raw)} B) md5 {hashlib.md5(raw).hexdigest()}')
    if '--no-verify' not in sys.argv:
        ours = decode_ecg(ecg.read_bytes())
        if ours == raw:
            print('ENGINE_MATCH: python decoder is bit-identical')
        else:
            print('MISMATCH: python decoder differs from engine')
            sys.exit(1)


if __name__ == '__main__':
    main()
