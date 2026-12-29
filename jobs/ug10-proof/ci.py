"""Verify evidence on hosted runners only. Never execute contents of an archive."""
import os,hashlib,subprocess,json,re
from pathlib import Path
if os.environ.get('RUNNER_ENVIRONMENT')!='github-hosted':raise RuntimeError()
out=Path('out');out.mkdir(exist_ok=True)
remote='https://github.com/huhongchuan0422-creator/xuanjun-cad-tools.git'
joblist=json.loads(Path(__file__).with_name('jobs.json').read_text())
work=Path(os.environ['RUNNER_TEMP'])/'evidence-inspection'
work.mkdir(exist_ok=False)
def git(*args):
    return subprocess.check_output(['git',*args],cwd=work)
git('init','-q')
records={}
for job,ref in joblist.items():
    assert job.isdigit() and re.fullmatch('[0-9a-f]{40}',ref)
    git('fetch','--quiet','--depth=1','--no-tags',remote,ref)
    assert git('rev-parse','FETCH_HEAD').decode().strip()==ref
    rows=git('ls-tree','-r','-l',ref).decode().splitlines()
    entries={}
    for row in rows:
        fields,name=row.split('\t')
        mode,kind,obj,size=fields.split()
        assert kind=='blob' and mode=='100644'
        entries[name]=[obj,int(size)]
    def blob(n):return git('cat-file','blob',entries[n][0])
    manifest=blob('SHA256SUMS')
    listed={k.removeprefix('./'):digest for digest,k in (row.split('  ',1) for row in manifest.decode().splitlines())}
    assert sorted(listed)==sorted(set(entries)-{'SHA256SUMS'})
    for n,digest in listed.items():
        data=blob(n)
        assert len(data)==entries[n][1] and hashlib.sha256(data).hexdigest()==digest
    source=blob('SOURCE').decode().strip()
    assert source.split()[1]==job
    records[job]=dict(source=source,archive=ref,verified=len(listed),manifest_sha=hashlib.sha256(manifest).hexdigest(),
        files=[dict(path=n,bytes=entries[n][1],sha=listed[n]) for n in sorted(listed) if n.endswith(('.stp','.json','.csv','.png','.jpg'))])
    print(job,ref,len(listed),'verified',flush=True)
(out/'review-index.json').write_text(json.dumps(records,ensure_ascii=False))
(out/'archive-check.json').write_text(json.dumps({k:{t:x[t] for t in ('source','archive','verified','manifest_sha')} for k,x in records.items()},indent=2))
