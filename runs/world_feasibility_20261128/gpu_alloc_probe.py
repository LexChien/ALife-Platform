import torch,subprocess
print(subprocess.run(["free","-m"],capture_output=True,text=True).stdout.splitlines()[1])
for chunk_mb in (64,16):
    L=[]; tot=0
    try:
        while tot<1536:
            L.append(torch.empty(chunk_mb*2**18,device="cuda")); tot+=chunk_mb
        print("chunk",chunk_mb,"MB: allocated",tot,"MB without failure (cap 1536)")
    except Exception as e:
        print("chunk",chunk_mb,"MB: failed after",tot,"MB:",str(e)[:60])
    del L; torch.cuda.empty_cache()
print(subprocess.run(["free","-m"],capture_output=True,text=True).stdout.splitlines()[1])
