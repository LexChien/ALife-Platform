import torch,time,json,resource,os
out={}
def rss(): 
    return int([l for l in open("/proc/self/status") if l.startswith("VmRSS")][0].split()[1])/1024
out["rss_MB_after_import_torch"]=rss()
x=torch.zeros(1,device="cuda"); torch.cuda.synchronize()
out["rss_MB_after_cuda_init"]=rss()
a=torch.rand(2048,2048,device="cuda"); b=torch.rand(2048,2048,device="cuda")
for _ in range(3): a@b
torch.cuda.synchronize(); t=time.perf_counter(); n=40
for _ in range(n): a@b
torch.cuda.synchronize(); dt=time.perf_counter()-t
out["gpu_fp32_matmul_GFLOPs"]=2*2048**3*n/dt/1e9
a=a.double();b=b.double()
for _ in range(2): a@b
torch.cuda.synchronize(); t=time.perf_counter(); n=5
for _ in range(n): a@b
torch.cuda.synchronize(); dt=time.perf_counter()-t
out["gpu_fp64_matmul_GFLOPs"]=2*2048**3*n/dt/1e9
del a,b
def diff(N,F,n,dtype):
    c=torch.rand(F,N,N,device="cuda",dtype=dtype); k=0.2
    def step():
        lap=torch.roll(c,1,1); lap.add_(torch.roll(c,-1,1)); lap.add_(torch.roll(c,1,2)); lap.add_(torch.roll(c,-1,2)); lap.sub_(4*c); c.add_(lap,alpha=k)
    for _ in range(3): step()
    torch.cuda.synchronize(); t=time.perf_counter()
    for _ in range(n): step()
    torch.cuda.synchronize(); return (time.perf_counter()-t)/n*1e3
for N,n in ((256,100),(1024,20)):
    out[f"diffusion_{N}x{N}x16_ms_fp32"]=diff(N,16,n,torch.float32)
    try: out[f"diffusion_{N}x{N}x16_ms_fp64"]=diff(N,16,n,torch.float64)
    except Exception as e: out[f"diffusion_{N}x{N}x16_ms_fp64"]="FAILED "+str(e)[:50]
    torch.cuda.empty_cache()
out["rss_MB_end"]=rss()
print(json.dumps(out,indent=1))
