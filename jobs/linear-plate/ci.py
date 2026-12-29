"""Cloud adapter for AC1021 plate. Work on a scratch copy only."""
import os, sys, shutil, hashlib, re, subprocess as sp, json, pathlib as pl
from collections import Counter
P=pl.Path
out=P('out')
out.mkdir(exist_ok=True)
f=P('inputs/plate.dwg')
if not f.exists(): sys.exit(0)
assert hashlib.sha256(f.read_bytes()).hexdigest().upper()=='25C0DCF01AF1B4D5A670C76B2CA65E0ACBB50EFC6F55DADF8F62345BD6427256'
assert f.read_bytes()[:6]==b'AC1021'
here=P(__file__).resolve().parent
work=P(os.environ['RUNNER_TEMP'])/'drawing'
work.mkdir(exist_ok=True)
def run(args,limit=90,**kw):
    x=sp.run(list(map(str,args)),stdout=sp.PIPE,stderr=sp.STDOUT,timeout=limit,**kw)
    if x.returncode:
        print('command status',str(args[0]),x.returncode,x.stdout.decode('utf8','replace')[-210:])
        raise RuntimeError('command failed')
    return x.stdout.decode('utf8','replace')
def fetch():
    # Runners include xvfb and the Qt platform dependencies.
    try:run(['sudo','apt-get','-qq','update'],100)
    except Exception:pass
    run(['sudo','apt-get','install','-y','-qq','libxkbcommon-x11-0','libxcb-cursor0','libxcb-xinerama0','libxcb-icccm4','libxcb-image0','libxcb-keysyms1','libxcb-render-util0','xvfb','xauth','libgl1','libopengl0','libglu1-mesa','libfontconfig1','libxrender1','libsm6','libegl1','libxcb-shape0','libxcb-xfixes0','libxcb-render0','libxcb-randr0','libxcb-sync1','libxcb-xkb1','libx11-xcb1','libxcb-util1','libcups2t64','libdbus-1-3','fonts-noto-cjk','libxcb-util1'],150)
    url='https://www.opendesign.com/guestfiles/get?filename=ODAFileConverter_QT6_lnxX64_11dll.'
    for ext in ('deb','AppImage'):
        try:
            loc=work/('oda.'+ext)
            run(['curl','--proto','=https','--proto-redir','=https','-fsSL','--retry','1','--max-time','64',url+ext,'-o',loc],135)
            with loc.open('rb') as fp: head=fp.read(8)
            print(ext,loc.stat().st_size,head[:4])
            if ext=='deb' and head.startswith(b'!<arch>'):
                run(['dpkg-deb','-x',loc,work/'root'])
                root=work/'root'
                bins=[b for b in root.rglob('ODAFileConverter') if b.is_file() and not b.is_symlink()]
                if not bins: continue
                exe=max(bins,key=lambda b:b.stat().st_size)
            elif ext=='AppImage' and head.startswith(b'\x7fELF'):
                loc.chmod(0o700)
                run([loc,'--appimage-extract'],cwd=work)
                root=work/'squashfs-root'
                exe=root/'AppRun'
            else: continue
            env=os.environ.copy()
            env['LD_LIBRARY_PATH']=':'.join(map(str,[exe.parent,exe.parent/'lib',root/'usr/lib']))
            env['QT_QPA_PLATFORM']='xcb'
            if ext=='deb':
                print([a.strip() for a in run(['ldd',exe],env=env).splitlines() if 'not found' in a])
            print('ODA',exe.name,hashlib.sha256(loc.read_bytes()).hexdigest())
            return exe,env
        except Exception as e: print('ODA',ext,type(e).__name__)
    raise RuntimeError('No converter')
def convert(src,dst,fmt):
    src=src.resolve()
    dst=dst.resolve()
    dst.mkdir(exist_ok=True)
    isolated=work/('in_'+dst.name)
    isolated.mkdir(exist_ok=True)
    shutil.copy2(src,isolated/src.name)
    log=run(['xvfb-run','-a',exe,isolated,dst,'ACAD2007',fmt,0,0,'*'+src.suffix],120,env=env,cwd=exe.parent)
    files=[p for p in dst.iterdir() if p.suffix.lower()=='.'+fmt.lower()]
    print('Converted',fmt,len(files),log[-160:])
    if len(files)!=1: raise RuntimeError('missing '+fmt)
    return files[0]
def fallback():
    # MIT, @node-projects/acad-ts. Collect a structural inventory only.
    run(['npm','install','--no-audit','--no-fund','--ignore-scripts','@node-projects/acad-ts@3.7.3'],cwd=work)
    script=work/'read.mjs'
    script.write_text("""import fs from 'node:fs';
import {DwgReader} from '@node-projects/acad-ts';
const b=fs.readFileSync(process.argv[2]);let n=0;
const doc=DwgReader.readFromStream(b.buffer.slice(b.byteOffset,b.byteOffset+b.byteLength),()=>{n++});
const list=[...doc.modelSpace.entities],group={};
const rows=[];for(const e of list){let k=e.constructor.name;group[k]=1+(group[k]||0);if(e.value||e.text||e.block?.name)rows.push([k,e.value||e.text||e.block?.name,e.insertPoint?.x,e.insertPoint?.y,e.layer?.name]);}
fs.writeFileSync('out/objects.json',JSON.stringify({n,group,rows:rows.slice(0,2400)},null,1));""")
    run(['node','--max-old-space-size=4608',script,f],110)
try:
    exe,env=fetch()
    source=convert(f,work/'original','DXF')
except Exception:
    fallback()
    raise
run([sys.executable,'-m','pip','install','-q','ezdxf==1.4.3','matplotlib==3.10.8'],140)
import ezdxf
from ezdxf import bbox
doc=ezdxf.readfile(source)
M=doc.modelspace()
def summary(entities):
    return dict(Counter(e.dxftype() for e in entities))
def view(e):
    at=e.dxf
    typ=e.dxftype()
    xy=at.get('insert') if at.is_supported('insert') else None
    text=e.plain_text() if typ in ('MTEXT','TEXT','ATTRIB','ATTDEF') else at.get('name','') if at.is_supported('name') else ''
    return [at.handle,typ,at.layer,*([round(x,3) for x in xy] if xy is not None else []),text[:2000]]
info={'version':doc.dxfversion,'units':doc.units,'model':summary(M),'extents':[list(doc.header[v]) for v in ('$EXTMIN','$EXTMAX')],'layouts':{l.name:summary(l) for l in doc.layouts},'layers':dict(Counter(e.dxf.layer for e in M)),'styles':[d.dxf.name for d in doc.dimstyles],'blocks':len(doc.blocks)}
(out/'drawing.json').write_text(json.dumps(info,ensure_ascii=False,indent=1))
print('Inventory',len(M),len(doc.blocks),len(doc.layouts))
records=[]
for b in doc.blocks:
    if b.name.startswith('*D'):continue
    for e in b.query('TEXT MTEXT INSERT ATTRIB ATTDEF'):
        rec=[b.name]+view(e)
        records.append(json.dumps(rec,ensure_ascii=False))
        if e.dxftype()=='INSERT':
            for a in e.attribs: records.append(json.dumps([b.name]+view(a),ensure_ascii=False))
(out/'labels.txt').write_text('\n'.join(records))
# Collect geometry by drawing coordinates without disturbing block transforms.
import math
tiles=Counter()
imps=[]
for e in M:
    a=e.dxf
    typ=e.dxftype()
    if typ=='INSERT':
        imps.append([a.name,*[round(x,3) for x in a.insert][:2],round(a.xscale,4),round(a.rotation,3)])
    if typ=='LINE':
        point=a.start
    elif typ in ('CIRCLE','ARC'):
        point=a.center
    elif typ in ('TEXT','MTEXT','INSERT'):point=a.insert
    else:continue
    tiles[(math.floor(point.x/500),math.floor(point.y/500))]+=1
(out/'grid.json').write_text(json.dumps({'tiles':[[*p,n] for p,n in tiles.most_common(500)],'inserts':imps[:1000]},ensure_ascii=False))
(out/'blocks.txt').write_text('\n'.join(json.dumps([b.name,len(b),summary(b)],ensure_ascii=False) for b in doc.blocks if not b.name.startswith('*D')))
(out/'dimensions.txt').write_text('\n'.join(json.dumps([e.dxf.handle,e.dxf.dimstyle,e.dxf.layer,e.dxf.text,list(e.dxf.defpoint),list(e.dxf.text_midpoint) if e.dxf.hasattr('text_midpoint') else []]) for e in M.query('DIMENSION')))

template=here/'annotate.py'
if template.is_file(): exec(compile(template.read_text(),str(template),'exec'))
