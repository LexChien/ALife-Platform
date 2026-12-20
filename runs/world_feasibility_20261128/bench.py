# Andreeva read-only micro-benchmark for Plan 46-49 feasibility. Lives in /tmp, not in the repo. Short (<~60 s).
import time, json, os, sys, resource
import numpy as np, torch
out = {}
dev = "cuda"
def sync(): torch.cuda.synchronize()
def timeit(fn, n, warm=3):
    for _ in range(warm): fn()
    sync(); t=time.perf_counter()
    for _ in range(n): fn()
    sync(); return (time.perf_counter()-t)/n

# 1. Diffusion (explicit FD, 5-point, D*dt/dx^2 = 0.2 <= 1/4) GPU
def diff_bench(N, F, n):
    c = torch.rand(F, N, N, device=dev)
    k = 0.2
    def step():
        nonlocal c
        lap = torch.roll(c,1,1); lap.add_(torch.roll(c,-1,1)); lap.add_(torch.roll(c,1,2)); lap.add_(torch.roll(c,-1,2)); lap.sub_(4*c)
        c.add_(lap, alpha=k)
    torch.cuda.reset_peak_memory_stats()
    t = timeit(step, n)
    return {"grid":f"{N}x{N}","fields":F,"ms_per_step":t*1e3,"steps_per_s":1/t,"field_MB":F*N*N*4/2**20,"peak_alloc_MB":torch.cuda.max_memory_allocated()/2**20}
def safe(fn,*a):
    try: return fn(*a)
    except Exception as e: return {"FAILED":str(e)[:80],"args":a}
out["gpu_diffusion"] = [safe(diff_bench,64,16,200), safe(diff_bench,256,16,100), safe(diff_bench,1024,16,30)]
torch.cuda.empty_cache()
# mass conservation check on torch float32 / float64 periodic diffusion
c = torch.rand(1,256,256,device=dev,dtype=torch.float64); m0=c.sum().item()
for _ in range(200):
    c = c + 0.2*(torch.roll(c,1,1)+torch.roll(c,-1,1)+torch.roll(c,1,2)+torch.roll(c,-1,2)-4*c)
out["diffusion_closure_float64_rel_err_200steps"] = abs(c.sum().item()-m0)/m0
c = torch.rand(1,256,256,device=dev,dtype=torch.float32); m0=c.double().sum().item()
for _ in range(200):
    c = c + 0.2*(torch.roll(c,1,1)+torch.roll(c,-1,1)+torch.roll(c,1,2)+torch.roll(c,-1,2)-4*c)
out["diffusion_closure_float32_rel_err_200steps"] = abs(c.double().sum().item()-m0)/m0

# 2. Agent state update (512 float32 per individual) elementwise tick, GPU
def agent_bench(A, n):
    s = torch.rand(A,512,device=dev); p = torch.rand(1,512,device=dev)*0.01
    def step():
        s.mul_(0.999).add_(p).clamp_(0,1)
    torch.cuda.reset_peak_memory_stats()
    t = timeit(step, n)
    return {"agents":A,"state_MB":A*512*4/2**20,"ms_per_tick":t*1e3,"ticks_per_s":1/t}
out["gpu_agent_state_tick"] = [safe(agent_bench,1000,200), safe(agent_bench,10000,100), safe(agent_bench,100000,20)]
torch.cuda.empty_cache()

# 3. Batched ODE: Bergman minimal model (3 states) RK4, one row per individual
def bergman_bench(A, n):
    p1,p2,p3,n_,gamma,h,Gb,Ib = 0.03,0.02,1e-5,0.09,0.004,80.0,90.0,7.0
    y = torch.stack([torch.full((A,),Gb),torch.zeros(A),torch.full((A,),Ib)],1).to(dev)
    y[:,0]+=torch.rand(A,device=dev)*50
    def f(y):
        G,X,I = y[:,0],y[:,1],y[:,2]
        dG = -(p1+X)*G + p1*Gb
        dX = -p2*X + p3*(I-Ib)
        dI = -n_*I + gamma*torch.clamp(G-h,min=0)*0 + 0.0*G
        return torch.stack([dG,dX,dI],1)
    dt=1.0
    def step():
        nonlocal y
        k1=f(y);k2=f(y+0.5*dt*k1);k3=f(y+0.5*dt*k2);k4=f(y+dt*k3)
        y = y+dt/6*(k1+2*k2+2*k3+k4)
    t = timeit(step, n)
    return {"individuals":A,"ms_per_rk4_step":t*1e3,"indiv_steps_per_s":A/t}
out["gpu_batched_ode_bergman_rk4"] = [safe(bergman_bench,10000,100), safe(bergman_bench,100000,50)]

# 4. CPU (numpy 1 thread) reference: diffusion 64x64x16 and 1024x1024x16
def cpu_diff(N,F,n):
    c = np.random.rand(F,N,N).astype(np.float32)
    t=time.perf_counter()
    for _ in range(n):
        c = c + 0.2*(np.roll(c,1,1)+np.roll(c,-1,1)+np.roll(c,1,2)+np.roll(c,-1,2)-4*c)
    dt=(time.perf_counter()-t)/n
    return {"grid":f"{N}x{N}","fields":F,"ms_per_step":dt*1e3,"steps_per_s":1/dt}
out["cpu_numpy_diffusion_1thread"] = [cpu_diff(64,16,100), cpu_diff(256,16,20), cpu_diff(1024,16,3)]
# CPU pure-python agent loop (128 agents, ODE-lite per agent per tick)
def cpu_agents(A,n):
    import random
    st=[[random.random() for _ in range(8)] for _ in range(A)]
    t=time.perf_counter()
    for _ in range(n):
        for s in st:
            for i in range(8): s[i]=s[i]*0.999+0.001*s[(i+1)%8]
    dt=(time.perf_counter()-t)/n
    return {"agents":A,"ms_per_tick":dt*1e3,"ticks_per_s":1/dt}
out["cpu_python_agent_loop_8vars"] = [cpu_agents(128,200), cpu_agents(10000,3)]

# 5. Gillespie direct SSA, small artificial chemistry, numpy per-event python loop
def ssa(R, S, nev):
    rng=np.random.default_rng(1)
    x=rng.integers(50,200,size=S).astype(np.int64)
    k=rng.random(R)*0.01
    rea=rng.integers(0,S,size=(R,2)); prod=rng.integers(0,S,size=(R,2))
    t=time.perf_counter(); simt=0.0
    for _ in range(nev):
        a = k*x[rea[:,0]]*np.maximum(x[rea[:,1]]-(rea[:,0]==rea[:,1]),0)
        a0=a.sum()
        if a0<=0: break
        simt+=rng.exponential(1/a0)
        j=np.searchsorted(np.cumsum(a), rng.random()*a0)
        j=min(j,R-1)
        x[rea[j,0]]-=1; x[rea[j,1]]-=1; x[prod[j,0]]+=1; x[prod[j,1]]+=1
        np.maximum(x,0,out=x)
    dt=time.perf_counter()-t
    return {"reactions":R,"species":S,"events":nev,"events_per_s":nev/dt}
out["cpu_gillespie_ssa_python"] = [ssa(200,60,20000), ssa(2000,300,5000)]

# 6. Storage: events.jsonl append (fsync every 1000) and snapshot write 205 MB
d="/tmp/world_bench_andreeva/io"; os.makedirs(d,exist_ok=True)
t=time.perf_counter(); n=200000
with open(d+"/events.jsonl","w") as f:
    for i in range(n):
        f.write(json.dumps({"sim_t":i,"real_t":1.0e9+i,"id":i%1000,"ev":"birth","x":1.5,"y":2.5})+"\n")
        if i%1000==999: f.flush(); os.fsync(f.fileno())
dt=time.perf_counter()-t; sz=os.path.getsize(d+"/events.jsonl")
out["io_events_jsonl_fsync_per_1000"]={"events":n,"events_per_s":n/dt,"bytes_per_event":sz/n,"MB_per_s":sz/dt/2**20}
arr=np.random.rand(100000,512).astype(np.float32)
t=time.perf_counter()
with open(d+"/snap.bin","wb") as f:
    f.write(arr.tobytes()); f.flush(); os.fsync(f.fileno())
dt=time.perf_counter()-t
out["io_snapshot_100k_agents_205MB_fsync"]={"seconds":dt,"MB_per_s":arr.nbytes/dt/2**20}
import shutil; shutil.rmtree(d)

out["peak_rss_MB_host"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
out["gpu_peak_alloc_MB_total"]=torch.cuda.max_memory_allocated()/2**20
print(json.dumps(out,indent=1))
