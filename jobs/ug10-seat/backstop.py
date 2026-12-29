import json
from pathlib import Path
out=Path('out')
s=json.loads((out/'tube-loads.json').read_text())
cases=[]
for row in s['combined_scenarios']:
    for share in (0,.25,.5,.75,.9,1.):
        # Hypothetical ideal aligned stop at the clamp line; no parasitic moment.
        P=row['P_each_N']
        normals={}
        for name,pair in row['V_normal_minusX_plusX_N'].items():
            c=s['stations'][name]['land_normal_xz'][0][1]
            normals[name]=[r*(1-share)+P*share/(2*c) for r in pair]
        cases.append(dict(P=P,H=row['H_each_N'],fraction=share,minimum_N=min(min(z) for z in normals.values())))
(out/'backstop-study.json').write_text(json.dumps(dict(installed=False,release=False,assumption='hypothetical coaxial reaction only; no friction; changing antirotation moment requires new restraint checks',cases=cases)))
