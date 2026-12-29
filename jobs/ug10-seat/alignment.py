"""Conditional two-station alignment study. Never treat virtual readings as hardware feedback."""
import itertools,json,csv
import numpy as np
from scipy.spatial.transform import Rotation

def study(tmp,out,geom,uv,vx,pivot,delta,joint,reference_gap):
    old=json.loads((tmp/'r07-joint.json').read_text())
    assert len(old)==len(joint)==384
    assert all(a[:6]==b[:6] and (a[6]<=0)==(b[6]<=0) for a,b in zip(old,joint))
    assert sum(a[6]<=0 for a in old)==112
    u,w=uv
    stations=np.array([487.,310.])
    # Use only the rail mesh for the virtual readings. Each plane is
    # intersected anew after applying the incoming pose. No injection of
    # the actual offsets into the correction function.
    v,t=geom(158)
    edge=np.unique(np.sort(t[:,[0,1,1,2,2,0]].reshape(-1,2),axis=1),axis=0)
    segment=v[edge]-pivot
    centre=pivot+delta
    def read(R,translation):
        a,b=(segment@R.T+translation+centre).transpose(1,0,2)
        sections=[]
        for y in stations:
            take=(a[:,1]<=y)&(b[:,1]>y)|(b[:,1]<=y)&(a[:,1]>y)
            x=a[take];r=b[take]-x
            assert len(x)>=8
            poly=(x+r*((y-x[:,1])/r[:,1])[:,None]-centre)@uv.T
            sections.append(poly.max(0))
        return np.array(sections)
    zero=read(np.eye(3),np.zeros(3))
    radius=np.linalg.norm(vx-pivot,axis=1).max()
    # Gauge corrections: reseat the primary, then remove angular mismatch
    # using the difference of the two stations. Finite setting increments.
    def correction(z):
        z=np.round(z/.01)*.01
        slopes=(z[0]-z[1])/(stations[0]-stations[1])
        shift=z[0]-(stations[0]-380.)*slopes
        vector=-np.cross([0.,1.,0.],slopes@uv)
        return Rotation.from_rotvec(vector).as_matrix(),-shift@uv
    bounds=[0.,.005,.01,.02,.03,.05]
    results=[];corners=np.array(list(itertools.product([-1,1],repeat=4))).reshape(16,2,2)
    def limit(Q,d,R,t):
        # Rigid displacement bound for all vertices AND all translated
        # triangles swept along the same insertion vector.
        return float(reference_gap-np.linalg.norm(Q@t+d)-radius*np.linalg.norm(Q@R-np.eye(3),ord=2))
    for row in joint:
        deg,mm,x,y,i,k,base,_=row
        R=Rotation.from_rotvec(np.deg2rad(deg)*(x*u+y*w)).as_matrix()
        t=mm*(i*u+k*w)
        z=read(R,t)-zero
        gaps=[]
        for err in bounds:
            series=corners if err else corners[:1]
            gaps.append(min(limit(*correction(z+sign*err),R,t) for sign in series))
        results.append([*row[:7],*z.ravel().tolist(),*gaps])
    with (out/'two-station.csv').open('w',encoding='utf-8-sig',newline='') as f:
        wr=csv.writer(f);wr.writerow(['deg','mm','s1','s2','su','sw','before','fixed_u','fixed_w','movable_u','movable_w']+['bound_mm_'+str(b) for b in bounds]);wr.writerows(results)
    data=np.array(results);failed=data[:,6]<=0
    summary=dict(release=False,assumed='manual reseat and angular reset before end plates; unverified reactions and capture',input_count=len(joint),r07_risks=int(failed.sum()),station_y=stations.tolist(),increment=.01,reference_gap=reference_gap,max_reading=np.abs(data[:,7:11]).max(0).tolist(),difference=np.abs(data[:,7:9]-data[:,9:11]).max(0).tolist(),radius=radius,scenarios=[])
    for i,err in enumerate(bounds):
        b=data[:,11+i]
        summary['scenarios'].append(dict(error=err,clear_bound=int((b>0).sum()),prior_risks_clear_bound=int((b[failed]>0).sum()),min_bound=float(b.min())))
    (out/'alignment.json').write_text(json.dumps(summary,indent=2))
