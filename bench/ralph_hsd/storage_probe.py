#!/usr/bin/env python3
"""First-touch read speed by depth into a run's xtc files: which storage tier serves them.

Weka on S3DF tiers cold data to an object store; a first read of tiered bytes runs at tens of
MB/s, SSD-resident bytes at GB/s, and page-cache hits faster still. /proc/self/io read_bytes
does NOT account wekafs reads on milano compute nodes, so this probe times the reads instead.
Reads 64 MB at each offset with 16 MB unbuffered chunks; offsets beyond a file are skipped.

  python storage_probe.py --exp tmo101204825 --run 231 [--streams 1 13] [--offsets-gb 0 0.5 2 8 20]
  python storage_probe.py --files /path/a.xtc2 /path/b.xtc2 --offsets-gb 0 4
Run it on the node whose cache state you care about, once per region: the probe itself warms
what it reads.
"""
import argparse, glob, os, socket, time

CHUNK = 16 * 1024**2
READ = 64 * 1024**2


def first_touch(path, off):
    t = time.time(); got = 0
    with open(path, 'rb', buffering=0) as f:
        f.seek(off)
        while got < READ:
            b = f.read(min(CHUNK, READ - got))
            if not b:
                break
            got += len(b)
    dt = time.time() - t
    return got, dt


def verdict(mbs):
    if mbs >= 800: return 'HOT (ssd or cache)'
    if mbs >= 100: return 'ssd, contended?'
    return 'COLD TIER (object store)'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--exp'); p.add_argument('--run', type=int)
    p.add_argument('--root', default=os.environ.get('SIT_PSDM_DATA', '/sdf/data/lcls/ds'),
                   help='psdm root (default SIT_PSDM_DATA or /sdf/data/lcls/ds); use /sdf/data/lcls/drpsrcf/ffb for the FFB')
    p.add_argument('--streams', type=int, nargs='*', help='stream numbers (default: the 3 largest files)')
    p.add_argument('--files', nargs='*')
    p.add_argument('--offsets-gb', type=float, nargs='*', default=[0, 0.5, 2, 8, 20])
    a = p.parse_args()
    files = a.files or []
    if a.exp:
        pat = f'{a.root}/tmo/{a.exp}/xtc/{a.exp}-r{a.run:04d}-s*-c000.xtc2'
        allf = sorted(glob.glob(pat))
        if a.streams:
            files += [f for f in allf if any(f'-s{s:03d}-' in f for s in a.streams)]
        else:
            files += sorted(allf, key=os.path.getsize)[-3:]
    print(f'[storage_probe] host {socket.gethostname()}  {len(files)} files  offsets GB {a.offsets_gb}')
    print(f'  {"file":<42} {"size_GB":>8} {"off_GB":>7} {"MB/s":>9}  verdict')
    for f in files:
        size = os.path.getsize(f)
        for og in a.offsets_gb:
            off = int(og * 1024**3)
            if off + READ > size:
                continue
            got, dt = first_touch(f, off)
            mbs = got / dt / 1e6
            print(f'  {os.path.basename(f):<42} {size/1e9:>8.1f} {og:>7.1f} {mbs:>9.0f}  {verdict(mbs)}', flush=True)


if __name__ == '__main__':
    main()
