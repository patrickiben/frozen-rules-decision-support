#!/usr/bin/env python3
"""Literal feature collision census of the frozen I HOPE-lite encoding."""
import collections, hashlib, json, pathlib, zlib
P=pathlib.Path(__file__).resolve()
A=['temporary_hose_wrap','duct_tape_only_patch','improvised_insulation']
D=['fluid_leak','mechanical_binding','cold_exposure']
tokens={}
for a in A:
    for d in D:
        for t in [f'plan={a}',f'domain_cluster={d}',f'plan={a}|domain_cluster={d}']:
            tokens[t]=zlib.crc32(t.encode())%64
b=collections.defaultdict(list)
for token,idx in tokens.items():b[idx].append(token)
record={'scope':'Post hoc mechanics census on the exact native action/domain names, not a policy evaluation.',
        'dimension':64,'tokens':tokens,'collisions':{str(k):v for k,v in b.items() if len(v)>1},
        'producer_sha256':hashlib.sha256(P.read_bytes()).hexdigest()}
(P.parent/'I_FEATURE_COLLISIONS.json').write_text(json.dumps(record,indent=2,sort_keys=True)+'\n')
print(json.dumps(record['collisions'],indent=2))
