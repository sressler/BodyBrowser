#!/usr/bin/env python3
"""Build the bodydata/*.txt files used by showdata.html.

Usage: python3 build_bodydata.py OUT_DIR FOLDER [FOLDER ...] [--blnd DIR ...]

Each FOLDER is a CAESAR 'a' data folder (…/data/a1 … a21) holding the survey tables
(DemographicsEnglishN / ItalyDemographicsN / DutchDemographicsN, …MeasurementsEnglishN,
…ExtractedStandingEnglishN, …ExtractedSeatedEnglishN) and landmarks/*.lnd for the standing
(a) scans. Every subject in the tables is written. --blnd DIR adds the seated (b) landmark
files found in DIR (e.g. …/data/b1/landmarks); it can be given any number of times.

Subjects are keyed by scan name: csrNNNN (US and Italy) or nl_NNNN (Netherlands, by the NL
subject number). Output: one JSON file per 100 subject numbers and per series, stored as .txt
because the artifact host does not serve .json:
  bodydata/csr0001.txt  csr subjects 1-100,  bodydata/nl1001.txt  nl subjects 1001-1100, …
Date of birth is left out.
"""
import csv, glob, json, os, re, sys

KEYS = ('Subject Number', 'NL Subject')

def table(path):
    rows = list(csv.reader(open(path, encoding='latin-1')))
    head = [h.strip() for h in rows[0]]
    return head, [[c.strip() for c in r] for r in rows[1:] if r and any(c.strip() for c in r)]

def num(v):
    if v == '':
        return None
    try:
        return float(v)
    except ValueError:
        return v

def lnd(path):
    head, pts = [], []
    for line in open(path, encoding='latin-1'):
        line = line.rstrip('\n')
        p = line.split()
        if len(p) >= 8 and re.fullmatch(r'\d+', p[0]):
            try:
                pts.append([int(p[0]), p[1], p[2]] + [float(x) for x in p[3:7]] + [' '.join(p[7:])])
                continue
            except ValueError:
                pass
        if line.strip() and not line.startswith('END'):
            head.append(line.strip())
    return {'h': head, 'p': pts} if pts else None

def scan_key(name):
    m = re.match(r'(csr|nl)_?(\d+)([ab])', name, re.I)
    return (m.group(1).lower(), int(m.group(2)), m.group(3).lower()) if m else None

def main():
    args = sys.argv[1:]
    blnd = []
    while '--blnd' in args:
        i = args.index('--blnd'); blnd.append(args[i + 1]); del args[i:i + 2]
    out_dir, folders = args[0], args[1:]
    subj = {}          # (series, n) -> record
    fields = {}        # (series, country) -> {kind: [names]}
    for d in folders:
        d = d.rstrip('/'); fn = os.path.basename(d)
        tabs = {}
        for kind, pat in (('dem', '*Demographics*'), ('meas', '*Measurements*English*'),
                          ('ext', '*ExtractedStanding*English*'), ('seat', '*ExtractedSeated*English*')):
            c = [p for p in glob.glob(f'{d}/{pat}.txt') if 'Metric' not in p and 'Notes' not in p]
            if c:
                tabs[kind] = table(c[0])
        dutch = any('NL Subject' in h for h, _ in tabs.values())
        series = 'nl' if dutch else 'csr'
        country = 'nl' if dutch else ('it' if any(os.path.basename(p).startswith('Italy') for p in glob.glob(f'{d}/*.txt')) else 'us')
        for kind, (head, rows) in tabs.items():
            ki = head.index('NL Subject') if dutch else 0
            keep = [i for i, h in enumerate(head) if i != 0 and h not in KEYS and h != 'Date of Birth']
            F = fields.setdefault(country, {})
            F.setdefault(kind, [head[i] for i in keep])
            if F[kind] != [head[i] for i in keep]:
                print('warning: different columns in', d, kind)
            for r in rows:
                try:
                    n = int(float(r[ki]))
                except (ValueError, IndexError):
                    continue
                r = r + [''] * (len(head) - len(r))
                rec = subj.setdefault((series, n), {'f': fn, 'c': country})
                vals = [r[i] for i in keep]
                rec[kind] = vals if kind == 'dem' else [num(v) for v in vals]
        for p in glob.glob(f'{d}/landmarks/*.lnd'):
            k = scan_key(os.path.basename(p))
            if k and (k[0], k[1]) in subj:
                L = lnd(p)
                if L: subj[(k[0], k[1])]['l' + k[2]] = L
    for bd in blnd:
        for p in glob.glob(f'{bd}/*.lnd'):
            k = scan_key(os.path.basename(p))
            if k and (k[0], k[1]) in subj:
                L = lnd(p)
                if L: subj[(k[0], k[1])]['l' + k[2]] = L
    os.makedirs(out_dir, exist_ok=True)
    for old in glob.glob(f'{out_dir}/*.txt'):
        os.remove(old)
    chunks = {}
    for (series, n), rec in subj.items():
        o = {'f': rec['f'], 'c': rec['c']}
        for kind, kk in (('dem', 'd'), ('meas', 'm'), ('ext', 'e'), ('seat', 's')):
            if kind in rec: o[kk] = rec[kind]
        for t in 'ab':
            if 'l' + t in rec: o['l' + t] = rec['l' + t]
        chunks.setdefault((series, (n - 1) // 100 * 100 + 1), {})[n] = o
    index = []
    for (series, start), subs in sorted(chunks.items()):
        name = f'{series}{start:04d}.txt'
        used = sorted({v['c'] for v in subs.values()})
        json.dump({'fields': {c: fields[c] for c in used}, 'subjects': dict(sorted(subs.items()))},
                  open(f'{out_dir}/{name}', 'w'), separators=(',', ':'))
        index.append([name, len(subs), sum('la' in v for v in subs.values()), sum('lb' in v for v in subs.values())])
    json.dump({'files': index, 'subjects': len(subj),
               'a_landmarks': sum(i[2] for i in index), 'b_landmarks': sum(i[3] for i in index)},
              open(f'{out_dir}/index.txt', 'w'))
    print(len(subj), 'subjects in', len(index), 'files;', sum(i[2] for i in index), 'a and', sum(i[3] for i in index), 'b landmark files')

if __name__ == '__main__':
    main()
