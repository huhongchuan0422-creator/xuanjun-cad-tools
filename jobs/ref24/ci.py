from pathlib import Path
source=Path('jobs/ug10-seat/ci.py').read_text(encoding='utf-8-sig').split('root=P(__file__)')[0]
exec(compile(source.replace("('JT',)","('JT','DisplayJT')"),'reader','exec'))
base='https://github.com/huhongchuan0422-creator/xuanjun-cad-tools/releases/download/'
refs={'part':(base+'ug10-2-source-v1/2-reference.prt','7fd2ceae74687d7963ce6d39c130b80932f4c64ee57def01c3a421e36cea0040'),
'seat':(base+'ug10-seat-source-v1/seat-reference.prt','1d66f13943c97b9ef43e70508b049cbe0863cb8f7619822adeeb386834b56a85'),
'tube':('https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/5f4ab54deab8a1749823926917ed561b19d0eeaf/inputs/tube-reference.prt','df79f6d412375064274c1dbb41e678259707c58e548d37b960e177c7cc726815')}
def circles(v):
    for axis in range(3):
        u,w=(axis+1)%3,(axis+2)%3
        q=np.unique(np.round(v[:,[u,w]],3),axis=0)
        if len(q)<8:continue
        # Look for circular rims via planar ring samples on each axial slice.
        for z,n in zip(*np.unique(np.round(v[:,axis],3),return_counts=True)):
            if n<8 or n>350:continue
            p=np.unique(np.round(v[np.abs(v[:,axis]-z)<.00051][:,[u,w]],3),axis=0)
            if len(p)<8:continue
            for a in range(len(p)):
                pts=p[np.argsort(np.linalg.norm(p-p[a],axis=1))[:3]]
                A=2*(pts[1:]-pts[0])
                if abs(np.linalg.det(A))<.0001:continue
                c=np.linalg.solve(A,((pts[1:]-pts[0])**2).sum(axis=1))+pts[0]
                d=2*np.linalg.norm(pts[0]-c)
                if not 6.5<d<9.6:continue
                near=p[np.abs(np.linalg.norm(p-c,axis=1)-d/2)<.03]-c
                if len(near)<8:continue
                angles=np.sort(np.arctan2(near[:,1],near[:,0]))
                if np.diff(np.r_[angles,angles[0]+2*np.pi]).max()>1.5:continue
                yield [axis,z,*c,d,len(near)]
summary={}
for tag,(url,h) in refs.items():
    path=tmp/(tag+'.prt');fetch(url,path,h);gather(path,tag)
    for stream in ('JT','DisplayJT'):
        key=tag+'-'+stream;f=tmp/(key+'.npz')
        if not f.exists():continue
        data=np.load(f);v,t,o=[data[n] for n in ('xyz','tri','owner')]
        rings=[];counts=collections.Counter()
        for i in np.unique(o):
            p=v[np.unique(t[o==i])]
            if len(p)>14000:continue
            found={}
            for axis,z,x,y,d,n in circles(p):
                k=(axis,round(float(z),2),round(float(x),1),round(float(y),1))
                found[k]=[int(i),*k,round(float(d),2),n]
            rings.extend(found.values())
        for r in rings:counts[str(round(r[-2],1))]+=1
        save(key+'-rims.json',rings)
        summary[key]=dict(source=h,owners=len(np.unique(o)),rims=len(rings),diameters=counts.most_common(12),scope='axis-aligned JT rims only, no identification of holes, pins, threads or fits')
        save('references.json',summary)
assert len({k.split('-')[0] for k in summary})==3

