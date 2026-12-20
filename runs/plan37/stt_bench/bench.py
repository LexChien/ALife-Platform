import json, re, subprocess, time, wave
from pathlib import Path
import numpy as np
from faster_whisper import WhisperModel
OUT=Path("runs/plan37/stt_bench")
SENTS=["我今天很難過，可以陪我聊聊嗎？","請用一句話介紹你自己。","我好擔心明天的報告，怎麼辦？","氣死我了，客戶又改需求了。","太好了，實驗終於成功了！","請幫我記住我的研究暗語是藍色軌道。"]
VOICES=["Meijia","Flo (中文（台灣）)","Eddy (中文（台灣）)"]
clips=[]
for vi,v in enumerate(VOICES):
    for si,s in enumerate(SENTS):
        a=OUT/f"v{vi}_s{si}.aiff"; w=OUT/f"v{vi}_s{si}.wav"
        if not w.exists():
            subprocess.run(["say","-v",v,"-o",str(a),s],check=True); subprocess.run(["afconvert","-f","WAVE","-d","LEI16@16000","-c","1",str(a),str(w)],check=True); a.unlink()
        clips.append((v,s,w))
def pcm(p):
    x=wave.open(str(p)); return np.frombuffer(x.readframes(x.getnframes()),dtype=np.int16).astype(np.float32)/32768
def clean(s): return re.sub(r"[\s\W_]+","",s)
def cer(r,h):
    a,b=clean(r),clean(h); d=list(range(len(b)+1))
    for i in range(1,len(a)+1):
        prev,d[0]=d[0],i
        for j in range(1,len(b)+1):
            cur=d[j]; d[j]=min(d[j]+1,d[j-1]+1,prev+(a[i-1]!=b[j-1])); prev=cur
    return d[len(b)]/max(1,len(a))
res={}
for size in ["small","medium","large-v3-turbo"]:
    t=time.time(); m=WhisperModel(size,device="cpu",compute_type="int8",download_root="models/whisper"); load=time.time()-t
    rows=[]; tt=0
    for v,s,w in clips:
        t1=time.time(); segs,_=m.transcribe(pcm(w),language="zh",initial_prompt="以下是繁體中文的句子。",beam_size=5); h="".join(x.text for x in segs); dt=time.time()-t1; tt+=dt
        rows.append({"voice":v,"ref":s,"hyp":h,"cer":round(cer(s,h),3),"sec":round(dt,2)})
    res[size]={"load_s":round(load,1),"mean_cer":round(sum(r["cer"] for r in rows)/len(rows),3),"mean_sec":round(tt/len(rows),2),"rows":rows}
    print(size,res[size]["mean_cer"],res[size]["mean_sec"],flush=True)
json.dump({"label":"SYNTHETIC macOS say audio (3 zh_TW voices x 6 sentences), not human speech","results":res},open(OUT/"bench_report.json","w"),ensure_ascii=False,indent=1)
