import sys, numpy as np
sys.path.insert(0, sys.argv[1])
from cell.params import load_params
from cell.min_system import MinParams, _rates
mp = MinParams.from_params(load_params())
for L in (3.0, 4.0, 5.0):
  for seed in (7, 1, 2):
    dx=0.1; rng=np.random.default_rng(seed); n=int(round(L/dx)); dt=0.4*dx*dx/mp.D_um2_s
    D0=mp.mind_per_um*L/n; E0=mp.mine_per_um*L/n
    nADP=D0*(1+0.01*rng.standard_normal(n)); nADP*=D0*n/nADP.sum()
    nATP=np.zeros(n); nE=np.full(n,E0); Md=np.zeros(n); Mde=np.zeros(n)
    lap=lambda u:(np.concatenate(([u[0]],u,[u[-1]]))[2:]-2*u+np.concatenate(([u[0]],u,[u[-1]]))[:-2])*(mp.D_um2_s/dx/dx)
    every=max(int(0.2/dt),1); A=[]
    for s in range(int(300/dt)):
        a,r,h=_rates(mp,dx,nATP,nE,Md,Mde); ex=mp.s_exch*nADP
        nADP=nADP+dt*(lap(nADP)-ex+h); nATP=nATP+dt*(lap(nATP)+ex-a); nE=nE+dt*(lap(nE)+h-r); Md=Md+dt*(a-r); Mde=Mde+dt*(r-h)
        if s%every==0:
            m=Md+Mde; A.append(abs(m[:n//2].sum()-m[n-n//2:].sum())/max(m.sum(),1e-9))
    A=np.array(A); t=np.arange(A.size)*every*dt
    steady=np.percentile(A[t>200],95)
    # rolling max over 40 s
    w=int(40/(every*dt)); rm=np.array([A[max(0,i-w):i+1].max() for i in range(A.size)])
    on=t[np.argmax(rm>=0.5*steady)] if steady>0.05 else None
    print(f"L={L} seed={seed} steady_amp95={steady:.3f} onset(50% amp, rolling40s)={on}")
