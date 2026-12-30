from pathlib import Path
import sys
source=Path('jobs/ug10-seat')
sys.path.append(str(source.resolve()))
reader=(source/'ci.py').read_text(encoding='utf-8-sig')
exec(compile(reader.split("sp.run([sys.executable,'-m','pip','install','-q','scipy==")[0],'jt_input','exec'))
sp.run([sys.executable,'-m','pip','install','-q','scipy==1.16.3','cadquery==2.6.1','python-fcl==0.7.0.10','shapely==2.1.2'],check=True)
import concurrent.futures
base+='2cd613bdd7d12a48236badd47453827ec205c8c6/'
sums=tmp/'SHA256SUMS'
sp.run(['curl','-fsSL','--retry','3',base+'SHA256SUMS','-o',sums],check=True)
hashes={line.split('  ./')[1]:line[:64] for line in sums.read_text().splitlines()}
tags=['part','staged','tube','seat']
files=['regions.json','evaluation.json','stage-evaluation.json','sequence.json']+[t+s for t in tags for s in ('-inspection.json','-REVIEW-ONLY.stp')]
def obtain(name):fetch(base+name,tmp/name,hashes[name])
with concurrent.futures.ThreadPoolExecutor(4) as pool:list(pool.map(obtain,files))
shutil.copy2(tmp/'regions.json',out/'regions.json')
def build(t):
    run=sp.run([sys.executable,Path(__file__).with_name('front.py'),t],env=dict(os.environ,OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1'),stderr=sp.PIPE)
    if run.returncode:print(t,run.stderr.decode(errors='replace')[-1300:],flush=True)
    return run.returncode
with concurrent.futures.ThreadPoolExecutor(2) as pool:codes=list(pool.map(build,tags))
if not any(codes):sp.run([sys.executable,'jobs/front43/forces.py'],check=True)
save('inventory43.json',{p.name:[p.stat().st_size,sha(p)] for p in out.iterdir() if p.is_file()})
assert not any(codes),codes
