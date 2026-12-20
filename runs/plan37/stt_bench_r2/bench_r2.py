"""Plan 37 R2 V-track: STT config sweep on the same 18 SYNTHETIC say clips (runs/plan37/stt_bench/*.wav)
+ 6 extra Eddy clips at slower rate. Real models only. Not human speech."""
import json, re, subprocess, sys, time, wave
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "runs/plan37/stt_bench"; OUT = ROOT / "runs/plan37/stt_bench_r2"
sys.path.insert(0, str(SRC)); 
SENTS=["我今天很難過，可以陪我聊聊嗎？","請用一句話介紹你自己。","我好擔心明天的報告，怎麼辦？","氣死我了，客戶又改需求了。","太好了，實驗終於成功了！","請幫我記住我的研究暗語是藍色軌道。"]
VOICES=["Meijia","Flo (中文（台灣）)","Eddy (中文（台灣）)"]
clips=[(VOICES[vi],SENTS[si],SRC/f"v{vi}_s{si}.wav") for vi in range(3) for si in range(6)]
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
def to_trad(s):
    try:
        from opencc import OpenCC; return OpenCC("s2twp").convert(s)
    except Exception: return s
PROMPT="以下是繁體中文的句子。"
PROMPT_RICH="以下是台灣華語的日常對話，使用繁體中文：擔心、明天、報告、暗語、需求、實驗。"
res={}
def run(name, fn):
    rows=[]; tt=0
    for v,s,w in clips:
        t1=time.time(); h=fn(w); dt=time.time()-t1; tt+=dt
        rows.append({"voice":v,"ref":s,"hyp":h,"cer":round(cer(s,to_trad(h)),3),"sec":round(dt,2)})
    eddy=[r for r in rows if r["voice"].startswith("Eddy")]
    res[name]={"mean_cer":round(np.mean([r["cer"] for r in rows]),3),"eddy_cer":round(np.mean([r["cer"] for r in eddy]),3),
               "eddy_s2_cer":[r["cer"] for r in eddy][2],"mean_sec":round(tt/len(rows),2),"rows":rows}
    print(name,res[name]["mean_cer"],res[name]["eddy_cer"],res[name]["eddy_s2_cer"],res[name]["mean_sec"],flush=True)
from faster_whisper import WhisperModel
m=WhisperModel("medium",device="cpu",compute_type="int8",download_root=str(ROOT/"models/whisper"))
tx=lambda w,**k: "".join(x.text for x in m.transcribe(pcm(w),language="zh",beam_size=5,**k)[0])
run("fw_medium_baseline", lambda w: tx(w,initial_prompt=PROMPT))
run("fw_medium_vad", lambda w: tx(w,initial_prompt=PROMPT,vad_filter=True))
run("fw_medium_noprompt", lambda w: tx(w))
run("fw_medium_richprompt", lambda w: tx(w,initial_prompt=PROMPT_RICH))
run("fw_medium_beam10_nocond", lambda w: "".join(x.text for x in m.transcribe(pcm(w),language="zh",beam_size=10,initial_prompt=PROMPT,condition_on_previous_text=False)[0]))
del m
import mlx_whisper
mlx=lambda w,repo,**k: mlx_whisper.transcribe(pcm(w),path_or_hf_repo=repo,language="zh",**k)["text"]
run("mlx_large_v3_turbo", lambda w: mlx(w,"mlx-community/whisper-large-v3-turbo",initial_prompt=PROMPT))
try:
    run("mlx_large_v3", lambda w: mlx(w,"mlx-community/whisper-large-v3-mlx",initial_prompt=PROMPT))
except Exception as e:
    res["mlx_large_v3"]={"error":str(e)}; print("mlx_large_v3 error",e)
json.dump({"label":"SYNTHETIC macOS say audio (3 zh_TW voices x 6 sentences), not human speech","results":res},open(OUT/"bench_r2_report.json","w"),ensure_ascii=False,indent=1)
print("saved")
