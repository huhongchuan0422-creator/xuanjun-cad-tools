// Generate only within the protected job, using the existing R01 parameter source.
'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('inputs/layout.html','utf8');
const chunk=(a,b)=>{const i=html.indexOf(a),j=html.indexOf(b,i+1);assert(i>=0&&j>i);return html.slice(i,j)};
const core=chunk("const $=id=>","function reference(){");
const perm=chunk('const perm=',"function journal()");
const one = (s,a,b)=>{assert(s.split(a).length===2,a);return s.replace(a,b)};
function revise(s){
  // R01 is retained separately. Only two approach changes, no change in stroke or station count.
  s=one(s,"['A1',-284,84,-1,0,1","['A1',-284,73,-1,0,1");
  s=one(s,"['S7',123.5,365,-1,0,1","['S7',123.5,365,1,0,1");
  s=one(s,"['B1',328.5,210,1,0,0","['B1',328.5,200,1,0,0");
  s=one(s,"['B2',328.5,425,1,0,0","['B2',328.5,435,1,0,0");
  s=one(s,"与 B1 相距 215","与 B1 相距 235");
  // Closing hardware is represented by its installation envelope, not threads.
  s=one(s,"C(n+'_SHANK'+i,'alu',u,v,-165.5,8,39);",
    "C(n+'_SHANK'+i,'alu',u,v,-171,8,50);"+
    "const w=C(n+'_WASHER'+i,'rod',u,v,-185.8,16,1.6);drill(w,u,v,-185.8,8.4,4);"+
    "const nt=C(n+'_NUT'+i,'steel',u,v,-190,15.02,6.8);drill(nt,u,v,-190,8,9);");
  s=one(s,"pu,pv,56.5+up,10,51","pu,pv,57+up,10,52");
  s=one(s,"drill(lock,pu,pv,76+up,10.5,12);",
    "drill(lock,pu,pv,76+up,10,12);"+
    "const jam=C('JAM','steel',pu,pv,50+up,18.5,8);drill(jam,pu,pv,50+up,10,12);");
  s=one(s,"C('LOCK','dark',pu,pv,76+up,17,8)","C('LOCK','dark',pu,pv,76+up,18.5,8)");
  return s;
}
const extract=s=>vm.runInNewContext(s+'\n'+perm+'\n({closed:closedFixture(),opened:design(1).filter(p=>p.owner!=="mark"),nodes})',Object.create(null),{timeout:6000,contextCodeGeneration:{strings:false,wasm:false}});
const old=extract(core),model=extract(revise(core));
assert.equal(model.nodes.length,10);assert.equal(model.closed.length,411);
assert.equal(model.closed.filter(p=>p.name.includes('_NUT')).length,68);
assert.equal(model.closed.filter(p=>p.name.endsWith('_JAM')).length,7);
assert.equal(new Set(model.closed.map(p=>p.name)).size,model.closed.length);
assert.equal(model.closed.length,old.closed.length+143);
const emit=(f,v)=>fs.writeFileSync('out/'+f,JSON.stringify(v));
emit('review.json',{revision:'R03',candidateOnly:true,nodes:model.nodes,closed:model.closed,opened:model.opened,priorOpen:old.opened});
const num=a=>a.map(x=>{assert(Number.isFinite(x));return +x.toFixed(6)});
const rows=[];
for(const p of model.closed){
  assert(/^[A-Z0-9_]+$/.test(p.name));
  const box=p.shape==='B',c=p.center,d=p.size,ax=p.axis;
  const ori=c.map((v,i)=>v-(box?d[i]:ax[i]*d[1])/2);
  rows.push([p.shape,p.name,...num(ori),...num(box?d:[d[0],d[1],...ax])].join(','));
  for(const [mid,dia,h,a] of p.holes)rows.push(['H',p.name,...num(mid.map((x,i)=>x-h*a[i]/2)),...num([dia,h,...a])].join(','));
}
assert.equal(rows.length,717);fs.writeFileSync('out/B561_R03.csv',rows.join('\r\n')+'\r\n');
