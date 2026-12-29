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
# Nonlinear force envelope sensitivity. No recommended force range.
from itertools import product
import numpy as np
dataset=[]
for top,side in product([100,250,500],[50,100,200]):
    minimum=1e10;maximum=0;count=0
    variants=[]
    for factors in product([.8,1.2],repeat=4):
        a,b,c,d=factors
        v=np.array([a*top,b*top]);h=np.zeros(2)
        for idx,link in enumerate(s['assumed_clock_load_path'].values()):
            H=side*(c,d)[idx]
            v-=H*link['jack_to_side_ratio']*np.array([1-link['jack_Y_fraction'],link['jack_Y_fraction']])
            h-=H*np.array([1-link['side_Y_fraction'],link['side_Y_fraction']])
        forces=[]
        for i,name in enumerate(['Near','Far']):
            x,z=s['stations'][name]['land_normal_xz'][0]
            forces.extend([float((v[i]/z+sign*h[i]/x)/2) for sign in [-1,1]])
        minimum=min(minimum,min(forces));maximum=max(maximum,max(forces))
        if min(forces)<=0:count+=1
        variants.append([*factors,*forces])
    dataset.append(dict(top=top,side=side,nonpositive=count,minimum=minimum,maximum=maximum,rows=variants))
(out/'unbalance.json').write_text(json.dumps(dataset))
