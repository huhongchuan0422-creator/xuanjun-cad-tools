from pathlib import Path
from collections import Counter
import hashlib, subprocess,os,json,re,zlib,olefile
assert os.getenv('RUNNER_ENVIRONMENT')=='github-hosted'
out=Path('out')
out.mkdir(exist_ok=True)
base='https://github.com/huhongchuan0422-creator/xuanjun-cad-tools/releases/download/'
refs={'part':(base+'ug10-2-source-v1/2-reference.prt','7fd2ceae74687d7963ce6d39c130b80932f4c64ee57def01c3a421e36cea0040'),
'seat':(base+'ug10-seat-source-v1/seat-reference.prt','1d66f13943c97b9ef43e70508b049cbe0863cb8f7619822adeeb386834b56a85'),
'tube':('https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/5f4ab54deab8a1749823926917ed561b19d0eeaf/inputs/tube-reference.prt','df79f6d412375064274c1dbb41e678259707c58e548d37b960e177c7cc726815')}
from bisect import bisect_right
catalog='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/2fa7deac8d39478f8f260c092d40f08a84c6d230/'
def get(url,p):
    subprocess.run(['curl','-fsSL','--retry','3',url,'-o',p],check=True)
    return p.read_bytes()
tmp=Path(os.environ['RUNNER_TEMP'])
hashes={line.split('  ./')[1]:line[:64] for line in get(catalog+'SHA256SUMS',tmp/'manifest').decode().splitlines()}
code=re.compile(rb'ACQS?[-_ ]?[0-9]{2,3}[xX*][0-9]{1,3}(?:[-_][A-Z0-9]{1,4}){0,2}',re.I)
def names(buf):
    names=set()
    for text in (buf,buf.replace(b'\x00',b'')):
        names.update(m.group().decode().upper() for m in code.finditer(text))
    return names
for tag,(url,digest) in refs.items():
    p=tmp/(tag+'.prt')
    assert hashlib.sha256(get(url,p)).hexdigest()==digest
    rows=[]
    with olefile.OleFileIO(str(p)) as doc:
        for sid,entry in enumerate(doc.listdir()):
            stream=entry[-1]
            data=doc.openstream(entry).read()
            starts=[m.start() for m in re.finditer(rb'Version \d+\.\d+',data)]
            parts={}
            if stream in ('JT','DisplayJT'):
                key=tag+'-'+stream+'-mesh.json'
                raw=get(catalog+key,tmp/key)
                assert hashlib.sha256(raw).hexdigest()==hashes[key]
                mesh=json.loads(raw)
                assert mesh['document_count']==len(starts)
                for i,n,*xyz in mesh['parts']:parts.setdefault(i,[]).append(xyz)
            for i,a in enumerate([-1]+starts):
                b=starts[i] if i<len(starts) else len(data)
                block=data[max(0,a):b]
                hits=names(block)
                for m in re.finditer(rb'\x78[\x01\x5e\x9c\xda]',block):
                    try:
                        z=zlib.decompressobj()
                        chunk=z.decompress(memoryview(block)[m.start():m.start()+8000000],16000000)
                        if z.eof and len(chunk)>32:hits.update(names(chunk))
                    except zlib.error:pass
                if hits:rows.append(dict(sid=sid,stream=stream if parts else 'other',index=i-1,candidates=sorted(hits),boxes=parts.get(i-1,[])))
    (out/(tag+'.json')).write_text(json.dumps(dict(release=False,source=digest,records=rows,
        scope='A code within a JT record may refer to its parent or a linked component. Bounds are component mesh extents, not certified installation dimensions.')))
