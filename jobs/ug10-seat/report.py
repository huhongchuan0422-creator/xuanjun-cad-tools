"""Join full-frame and early-stage checks without suppressing the original failures."""
import json,csv,sys
from pathlib import Path
out=Path(sys.argv[1])
def read(name):return json.loads((out/(name+'.json')).read_text())
full=read('evaluation')
stage=read('stage-evaluation')['seat']
sub={p['id']:p for p in stage['poses']}
assert set(sub)=={'S05','S08','S14'}
def passed(p):return not any(p['hits']) and not any(p['swept'])
seen=set();rows=[];events=[]
for k,item in full.items():
    for original in item['poses']:
        key=original['id']
        assert key not in seen
        seen.add(key)
        p=sub.get(key,original)
        op='staged' if key in sub else k
        rows.append([key,op,passed(original),passed(p),len(p['hits']),*p['swept'],round(p['work_angle'],4),p['tilt'],*p['axis'],p['reference_mesh'],p['projection_gap']])
        if not passed(p):events.append(key)
assert len(rows)==40
with (out/'route-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['zone','fixture','complete_assembly_clear','trial_route_clear','samples','start_retract','middle_retract','end_retract','traverse','assumed_transverse_degrees','inclination','axis_x','axis_y','axis_z','proxy_mesh_id','envelope_offset_mm']);w.writerows(rows)
report={'manufacturing_release':False,'route_intersections':events,'samples':sum(x[4] for x in rows),'sweeps':(len(rows)-1)*4+read('S13-full')['segments'],'S13_underside':read('S13-full')['verified_mesh'],'assembly_insertion':read('insertion'),'checks':{}}
for k in [*full,'staged']:
    data=read(k+'-inspection')
    report['checks'][k]={n:data[n] for n in ['count','internal','product_contacts','vertex_depth','detached','max_descriptor_delta_mm']}
report['independent_end_contact_pairs']=read('independent')
report['open_items']=['stage grouping and process approval','real datum and tolerance study','original layers and candidate ring classification','insertion and unloading','opening and release sequence','gun TCP and WPS angles','robot, services and transfer movements','load, clamp force and thermal distortion','weld trial and dimensional inspection']
(out/'review-status.json').write_text(json.dumps(report,indent=2))
