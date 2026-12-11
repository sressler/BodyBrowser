#!/usr/bin/env python3
"""Build the bodydata/*.txt files used by showdata.html.

Usage: python3 build_bodydata.py OUT_DIR N_SUBJECTS FOLDER [FOLDER ...]

Each FOLDER is a CAESAR data folder such as .../data/a1 (with DemographicsEnglish1.txt,
MeasurementsEnglish1.txt, ExtractedStandingEnglish1.txt, ExtractedSeatedEnglish1.txt and
landmarks/csrNNNNa.lnd). Landmark files for the seated scans are looked for in the matching
b folder (…/b1/landmarks/csrNNNNb.lnd) when it exists, else in a 'landmarks' folder given
with --lnd DIR (any number of times).

The first N_SUBJECTS subjects (by subject number) are written, 100 subject numbers per file:
bodydata/s0001.txt holds subjects 1-100, s0101.txt 101-200, and so on. Each file is JSON
(stored as .txt because the artifact host does not serve .json). Date of birth is left out.
"""
import csv, json, os, re, sys

def table(path):
    if not os.path.exists(path):
        return [], {}
    rows = list(csv.reader(open(path, encoding='latin-1')))
    head = [h.strip() for h in rows[0]]
    out = {}
    for r in rows[1:]:
        if r and r[0].strip():
            out[int(r[0])] = [c.strip() for c in r]
    return head, out

def num(v):
    try:
        return float(v) if v != '' else None
    except ValueError:
        return v

def lnd(path):
    if not path or not os.path.exists(path):
        return None
    head, pts = [], []
    for line in open(path, encoding='latin-1'):
        line = line.rstrip('\n')
        p = line.split()
        if len(p) >= 8 and re.fullmatch(r'\d+', p[0]):
            vals = [int(p[0]), p[1], p[2]] + [float(x) for x in p[3:7]] + [' '.join(p[7:])]
            pts.append(vals)
        elif line.strip() and not line.startswith('END'):
            head.append(line.strip())
    return {'h': head, 'p': pts}

def main():
    args = sys.argv[1:]
    extra = []
    while '--lnd' in args:
        i = args.index('--lnd'); extra.append(args[i + 1]); del args[i:i + 2]
    out_dir, n_sub, folders = args[0], int(args[1]), args[2:]
    F = {}; subj = {}
    for d in folders:
        n = re.search(r'(\d+)$', d.rstrip('/')).group(1)
        parts = {
            'dem': table(f'{d}/DemographicsEnglish{n}.txt'),
            'meas': table(f'{d}/MeasurementsEnglish{n}.txt'),
            'ext': table(f'{d}/ExtractedStandingEnglish{n}.txt'),
            'seat': table(f'{d}/ExtractedSeatedEnglish{n}.txt'),
        }
        bdir = re.sub(r'a(\d+)$', r'b\1', d.rstrip('/'))
        for k, (head, rows) in parts.items():
            if head:
                F.setdefault(k, head)
            for s, r in rows.items():
                subj.setdefault(s, {'folder': os.path.basename(d.rstrip('/'))})[k] = r
        for s in parts['dem'][1]:
            for t, base in (('a', d), ('b', bdir)):
                cands = [f'{base}/landmarks/csr{s:04d}{t}.lnd'] + [f'{e}/csr{s:04d}{t}.lnd' for e in extra]
                for c in cands:
                    L = lnd(c)
                    if L:
                        subj[s]['l' + t] = L; break
    keep = sorted(subj)[:n_sub]
    dob = F['dem'].index('Date of Birth') if 'Date of Birth' in F['dem'] else -1
    fields = {k: [h for i, h in enumerate(v) if not (k == 'dem' and i == dob)][1:] for k, v in F.items()}
    os.makedirs(out_dir, exist_ok=True)
    chunks = {}
    for s in keep:
        S = subj[s]; o = {'f': S['folder']}
        if 'dem' in S: o['d'] = [c for i, c in enumerate(S['dem']) if i != dob][1:]
        for k, kk in (('meas', 'm'), ('ext', 'e'), ('seat', 's')):
            if k in S: o[kk] = [num(c) for c in S[k][1:]]
        for t in 'ab':
            if 'l' + t in S: o['l' + t] = S['l' + t]
        chunks.setdefault((s - 1) // 100, {})[s] = o
    for c, subs in sorted(chunks.items()):
        name = f's{c * 100 + 1:04d}.txt'
        json.dump({'fields': fields, 'subjects': subs}, open(f'{out_dir}/{name}', 'w'), separators=(',', ':'))
        print(name, len(subs), 'subjects',
              sum('la' in v for v in subs.values()), 'a-landmarks',
              sum('lb' in v for v in subs.values()), 'b-landmarks')
    json.dump({'n': len(keep), 'first': keep[0], 'last': keep[-1], 'files': [f's{c * 100 + 1:04d}.txt' for c in sorted(chunks)]},
              open(f'{out_dir}/index.txt', 'w'))

if __name__ == '__main__':
    main()
