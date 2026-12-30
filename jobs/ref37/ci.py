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
rules={
'brand':r'AIR[ _-]?TAC|亚德客|亞德客',
'cylinder_word':r'气缸|氣缸|汽缸|气压缸|夹紧缸|夹持缸|CYLINDER',
'family':r'(?<![A-Z])(?:TACQ|ACQ|SDA|SCD|SCK|SCJ|SC|SU|SI|SE|MA|MAL|MI|TN|TR|TCL|TCM|TCK|TWQ|QCK|QDK|HFK|HFT|HFZ|CKZ|CKG|MGPM|MGP|CQ2|CDQ2|MKB|MK|MHC|MXS|CDM2)[A-Z]{0,3}[ _-]?(?:10|12|16|20|25|32|40|50|63|80|100|125)[ xX*×_-]{1,3}[0-9]{1,3}(?:[A-Z][A-Z0-9-]{0,6})?(?![0-9])',
'pressure':r'(?<![\d.])(?:0?\.\d{1,3}|[0-9]{1,3}(?:\.\d{1,2})?) *(?:MPA|BAR|兆帕)(?![A-Z])',
'force':r'(?<![\d.])\d{1,5}(?:\.\d{1,2})? *(?:KN|牛顿|牛頓|N/MM)(?![A-Z])',
'spring':r'压簧|弹簧|彈簧|SPRING',
'process':r'断气|保压|失压|试焊|焊接工艺|自锁|保力|焊枪|焊缝|WPS\b'
}
rx=re.compile('|'.join('(?P<'+k+'>'+v+')' for k,v in rules.items()),re.I)
def scan(block,counts):
    for enc in ('utf-8','gb18030','utf-16-le','utf-16-be'):
        for offset in (range(2) if '16' in enc else [0]):
            text=block[offset:].decode(enc,errors='replace')
            limited='\n'.join(re.findall(r'[A-Za-z0-9 _.*×/-]{4,}|[\u3400-\u9fff]{2,}',text))
            for match in rx.finditer(limited):
                key=match.lastgroup
                val=match.group().upper()
                if enc!='utf-8' and val.isascii() and '16' not in enc:continue
                if key in ('pressure','family','force','brand') and (len(val)>32 or not val.isprintable()):continue
                counts[(key,val)]+=1
for tag,(url,digest) in refs.items():
    p=Path(os.environ['RUNNER_TEMP'])/(tag+'.prt')
    subprocess.run(['curl','-fsSL','--retry','3',url,'-o',p],check=True)
    assert hashlib.sha256(p.read_bytes()).hexdigest()==digest
    groups=[]
    with olefile.OleFileIO(str(p)) as f:
        for i,entry in enumerate(f.listdir()):
            data=f.openstream(entry).read()
            counts=Counter();inflated=0
            def sample(buf):
                for off in range(0,len(buf),2000000):scan(buf[off:off+2000064],counts)
            sample(data)
            for m in re.finditer(rb'\x78[\x01\x5e\x9c\xda]',data):
                try:
                    z=zlib.decompressobj()
                    clear=z.decompress(memoryview(data)[m.start():m.start()+8000000],16000000)
                    if z.eof and len(clear)>32:
                        sample(clear);inflated+=1
                except zlib.error:pass
            groups.append(dict(index=i,bytes=len(data),inflated=inflated,matches=[[k,s,n] for (k,s),n in counts.most_common(200)]))
    (out/(tag+'.json')).write_text(json.dumps(dict(sha=digest,streams=groups,release=False,scope='Candidate tokens only, repeated decoding and binary coincidences possible. Not proof of brand, loads or absence.'),ensure_ascii=False))
