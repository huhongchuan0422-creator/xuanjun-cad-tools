import numpy as np,sys,fcl,tube
from pathlib import Path
from checks import make_fixture
tmp,out=map(Path,sys.argv[1:])
def mesh(v,t):
    b=fcl.BVHModel();b.beginModel(len(t),len(v));b.addSubModel(np.ascontiguousarray(v,dtype='float64'),np.ascontiguousarray(t,dtype='int32'));b.endModel()
    return b
d=np.load(tmp/'tube-JT.npz');v,tri,o=d['xyz'],d['tri'],d['owner']
used,ix=np.unique(tri[o!=23].ravel(),return_inverse=True)
make_fixture(tube,'tube',v[used],ix.reshape(-1,3),out,mesh)
