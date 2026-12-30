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
import sys,gc
raw='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/'
refs.update({
 'part-product':(raw+'ad244c874f4b26c8397b4b70e71860ffc09cd70a/inputs/2.prt','a913ab4d392e04229a7c8d19123501b35dd1339d711c04490ae89665fc1f1414'),
 'tube-product':(raw+'5f4ab54deab8a1749823926917ed561b19d0eeaf/inputs/tube.prt','1dd61ff5cb81af17807ec2e80861a8aba82785976df39cba8b285d69cbe27bb0'),
 'seat-product':(raw+'14806630f686122fd5636c6e6edec53cdaa25935/inputs/seat.prt','8b10bcce48f08fa8013109743e91b17597bab7f75707218fbef2fbeb6f4d85f6')})
tmp=Path(os.environ['RUNNER_TEMP'])
deps=tmp/'deps.txt'
deps.write_text('xtopen==0.4.0 --hash=sha256:832456dd65ea0c9bf52e10f62805e8f1d98cace138627e85637343fa26a2f4cb\n')
subprocess.run([sys.executable,'-m','pip','install','-q','--require-hashes','--no-deps','-r',deps],check=True)
import xtopen as xt
from xtopen.prt import extract_prt
for tag,(url,digest) in refs.items():
    p=tmp/(tag+'.prt')
    subprocess.run(['curl','-fsSL','--retry','3',url,'-o',p],check=True)
    assert hashlib.sha256(p.read_bytes()).hexdigest()==digest
    archive=extract_prt(p.read_bytes())
    reports=[]
    for s in archive.streams:
        row=dict(index=s.index,kind=s.kind,reported=s.body_count)
        reports.append(row)
        if s.kind in ('delta','deltas') or len(s.raw_xb)<=64:continue
        try:
            m=xt.extract_brep(xt.parse_xb(s.raw_xb))
            names=[str(b.get('name') or '') for b in m.bodies]
            tokens=Counter(m.group(0) for x in names for m in rx.finditer(x))
            row.update(bodies=len(names),named=sum(bool(n) for n in names),tokens=tokens,
                layers=Counter(str(b['appearance'].layer) for b in m.bodies),
                faces=Counter(str(f.appearance.layer) for f in m.faces.values()),
                attrs=sum('LAYER' in a.name.upper() for a in m.attributes))
            del m
        except Exception as ex:row['error']=type(ex).__name__
        gc.collect()
    (out/(tag+'.json')).write_text(json.dumps(dict(release=False,sha=digest,streams=reports),default=str))
    del archive
