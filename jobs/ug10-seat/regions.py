"""Physical grouping screen for the three related workpieces. Preserve unassigned geometry."""
import sys, numpy as np, json,itertools,csv
from scipy.spatial import cKDTree
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist
from scipy.sparse.csgraph import connected_components
from pathlib import Path
tmp,out=map(Path,sys.argv[1:3])
datasets={}
for tag in ('part','tube','seat'):
    data=np.load(tmp/(tag+'-JT.npz'))
    v,t,o=data['xyz'],data['tri'],data['owner']
    ids=sorted(map(int,np.unique(o)))
    datasets[tag]={i:np.unique(v[t[o==i].ravel()],axis=0) for i in ids}
sources=[('part',65,66),('tube',23,24),('seat',196,197)]
for tag,g,n in sources:assert set(datasets[tag])==set(range(n)),(tag,len(datasets[tag]))
def box(v):return np.r_[v.min(axis=0),v.max(axis=0)]
def arr(vec):return np.round(np.array(vec),5).tolist()
def center(v):
    x=box(v);return (x[:3]+x[3:])*.5
def compare(group,skip):
    a=datasets[group];b=datasets['seat']
    idx=[i for i in a if i!=skip]
    az=[box(a[i]) for i in idx];bz=[box(b[i]) for i in b]
    costs=cdist(az,bz,metric='chebyshev')
    ri,ci=linear_sum_assignment(costs)
    rows=[]
    for row,col in zip(ri,ci):
        u=a[idx[row]];v=b[int(col)]
        ab=cKDTree(u).query(v)[0];ba=cKDTree(v).query(u)[0]
        rows.append({'from':idx[row],'seat':int(col),'envelope_max_delta':round(costs[row,col],6),
                   'sample_vertex_bidirectional_max':round(max(ab.max(),ba.max()),5),
                   'sample_vertex_bidirectional_rms':round(float(np.mean(np.r_[ab,ba]**2)**.5),6)})
    return rows
links={k:compare(k,g) for k,g,n in sources[:2]}
prior={x['seat'] for m in links.values() for x in m}
assert len(prior)==88 and 196 not in prior
assert max(x['envelope_max_delta'] for m in links.values() for x in m)<.25
partgroups=[[5,42,14],[50,22,60],[63,34,6],[4,41,13],[43,15,32],[51,23,61]]
# DisplayJT for the original 2.prt and JT have separate namespaces. Match extents.
display=json.loads((tmp/'part-display.json').read_text())['parts']
pm={r[0]:r[2:] for r in display}
partids=sum(partgroups,[])
cc=cdist([pm[i] for i in partids],[box(datasets['part'][i]) for i in range(66)],metric='chebyshev')
ir,ic=linear_sum_assignment(cc)
assert max(cc[ir,ic])<.3
tojt={partids[r]:int(c) for r,c in zip(ir,ic)}
partgroups=[[tojt[i] for i in g] for g in partgroups]
tubeleft=[0,1,2,4,5,6,7,8,9,10,11,12,15,16,17,19,20,21]
seatsets=[[160,30,40],[12,47,71],[129,11,72],[94,38,97],[107,169,164],[21,63,138],[26,75,102],[43,92,33],[116,86,182],[114,156,23],[108,163,42],[177,151,143],[5,133,153],[24,172,119],[181,29,193],[183,60,15],[188,45,120],[89,189,185],[35,173,98],[134,74,147],[178,81,184],[65,88,25],[48,117,132],[62,77,82],[137,69,159],[141,111,83],[14,3,122],[168,179,154]]
def neighbours(m,keys):
    t=np.zeros((len(keys),len(keys)))
    for i,j in itertools.combinations(range(len(keys)),2):
        t[i,j]=t[j,i]=cdist(m[keys[i]],m[keys[j]]).min()
    return t
def components(keys,d,tol):
    n,indices=connected_components(d<=tol,directed=False)
    return [[keys[i] for i in np.where(indices==j)[0]] for j in range(n)]
tube=components(tubeleft,neighbours(datasets['tube'],tubeleft),.1)
tube.sort(key=lambda g:tuple(center(np.vstack([datasets['tube'][i] for i in g]))[[1,0]]))
groups={'part':partgroups,'tube':tube,'seat':seatsets}
results={'status':'candidate regions only; native layers and process not verified','links':links,'parts':{}}
for tag,gid,n in sources:
    a=datasets[tag];gs=groups[tag];idx=sum(gs,[])
    assert len(set(idx))==len(idx) and gid not in idx
    skip=prior if tag=='seat' else set()
    assert not set(idx)&skip
    remaining=set(a)-skip-set(idx)-{gid}
    assert len(skip)+len(idx)+1+len(remaining)==n
    o['circular_candidates_pending']=({'tube':[18,22],'seat':[6,13,142,180]}).get(tag,[])
    assert set(o['circular_candidates_pending'])<=remaining
    o['candidate_ring_centers']=[arr(center(a[v])) for v in o['circular_candidates_pending']]
    distances=neighbours(a,idx)
    o={'gun_candidate':gid,'inherited':len(skip),'screened':len(idx),'other_ids':sorted(remaining),'groups':[],
       'connectivity_at_gaps':{str(t):len(components(idx,distances,t)) for t in [.001,.01,.05,.1,.25,.5]}}
    for j,g in enumerate(gs):
        cloud=np.vstack([a[i] for i in g])
        ds=neighbours(a,g)
        tol=next(d for d in sorted(np.unique(ds)) if len(components(g,ds,d))==1)
        # These are document-space envelope centres, never welding TCPs.
        info={'id':tag[0].upper()+str(j+1).zfill(2),'pieces':g,'center':arr(center(cloud)),
            'span':arr(np.ptp(cloud,axis=0)),'max_bridge_mm':round(float(tol),6),
            'status':'joint zone candidate' if tol<=.25 else 'fragment grouping unresolved',
            'distance_to_existing_gun_vertices':round(float(cKDTree(a[gid]).query(cloud)[0].min()),4)}
        o['groups'].append(info)
    results['parts'][tag]=o
    print(tag,'joint candidates',len(gs),'remaining',len(remaining),'disjoint',sum(g['max_bridge_mm']>.25 for g in o['groups']))
(out/'regions.json').write_text(json.dumps(results,ensure_ascii=False,indent=1))
with (out/'region-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f)
    w.writerow(['输入','候选区','JT片段索引','包围盒中心X','包围盒中心Y','包围盒中心Z','最大分段接缝距离','源图层','焊缝身份','主枪位','工作角','沿程避碰','状态'])
    for k,o in results['parts'].items():
        for g in o['groups']:
            w.writerow([k,g['id'],' '.join(map(str,g['pieces'])),*g['center'],g['max_bridge_mm'],'未读取','待原图确认','未验','未验','未验','仅候选区' if g['max_bridge_mm']<=.25 else '分段待核'])
