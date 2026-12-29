"""Read the two designated CFB files on a GitHub hosted runner. Never execute file content."""
import hashlib,os,json,sys,subprocess as sp,shutil,tarfile,re,resource
from pathlib import Path as P
if os.getenv("RUNNER_ENVIRONMENT")!="github-hosted":raise RuntimeError("hosted jobs only")
out=P("out");out.mkdir(exist_ok=True)
tmp=P(os.environ['RUNNER_TEMP'])/"weld2"
tmp.mkdir(exist_ok=True)
def sha(f):
    with open(f,'rb') as fd:return hashlib.file_digest(fd,'sha256').hexdigest()
def fetch(url,where,checksum):
    sp.run(['curl','-fsSL','--proto','=https','--proto-redir','=https','--retry','1','--max-time','95',url,'-o',where],check=True)
    if sha(where)!=checksum:raise ValueError('invalid source hash')
root=P(__file__).resolve().parent
base='https://raw.githubusercontent.com/huhongchuan0422-creator/xuanjun-cad-tools/'
fetch(base+'0ea9219452dcccce8c7987526efe6bf1b2ae2776/tube-loads.json',out/'tube-loads.json','7370ea3a29b2420b6be05547923b379124868ca285427c458d826e7efe99addb')
fetch(base+'0ea9219452dcccce8c7987526efe6bf1b2ae2776/unbalance.json',out/'unbalance.json','1ad03d0fc13e01dbd0c87a8f9f999f13e2a3ac50b234a775de3d2c2893d1592a')
fetch(base+'0ea9219452dcccce8c7987526efe6bf1b2ae2776/R11-loads.csv',tmp/'r11-loads.csv','02af83939e13c6f8f2d7a7fdaa1f3f295cf6614594e40d8f8ca8a5ba26891bf1')
sp.run([sys.executable,root/'holding.py',tmp],check=True)
