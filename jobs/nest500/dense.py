def dense(q):
    from pack import _poses
    binary=work/'dense'
    sp.run(['g++','-O3','-std=c++17',here/'dense.cpp','-o',binary],check=True)
    lines=[]
    def mm(v):return int(round(1000*v))
    for k,p in q:
        poses=list(_poses(p))
        lines.append(f'{len(poses)} {p.area}')
        for ang,w,h,rects in poses:
            lines.append(f'{ang} {mm(w)} {mm(h)} {len(rects)}')
            lines.extend(' '.join(str(mm(v)) for v in r) for r in rects)
    log=[]
    for margin,gap in [(6,.81),(4,.51),(2,.41),(1,.31)]:
        data=[f'{len(q)} {mm(400-2*margin)} {mm(500-2*margin)} {mm(gap)}']+lines
        output=sp.check_output([binary],input=('\n'.join(data)+'\n').encode(),timeout=125).decode().splitlines()
        h,it=map(int,output[0].split())
        log.append([margin,gap,h/1000,it])
        (out/'dense.json').write_text(json.dumps(log))
        if h<=mm(500-2*margin):
            group={}
            for line in output[1:]:
                i,a,x,y=map(int,line.split())
                group[q[i][0]]=(a,x/1000+margin,y/1000+margin)
            return [group],margin,gap-.005
    return pack(q,margin=5,gap=.5),5,.5

