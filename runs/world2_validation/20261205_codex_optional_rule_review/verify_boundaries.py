"""Bind acceptance to the tested sources and recheck sealed manifests without writing to them."""
from hashlib import sha256
import json
from pathlib import Path
import platform
import subprocess

def digest(p):
    h=sha256()
    with p.open("rb") as f:
        for buf in iter(lambda:f.read(1024*1024), b""):
            h.update(buf)
    return h.hexdigest()

base=Path(__file__).resolve().parent
def manifest(path):
    return dict((rel, h) for h, rel in (s.split(None, 1) for s in path.read_text().splitlines()))
pinned=manifest(base/"candidate_start.sha256")
stable={p:digest(Path(p))==h for p,h in pinned.items()}
assert all(stable.values()), [name for name, ok in stable.items() if not ok]
new = json.loads((base/"independent.json").read_text())
sealed={}
for label, entry in new.items():
    directory = base/"cli_runs"/entry["run_id"]
    m=json.loads((directory/"manifest.json").read_text())
    assert all(m["source_hashes"].get(n)==h for n,h in pinned.items() if n.startswith("world2/"))
    sealed[label] = digest(directory/"sealed/SEALED_MANIFEST.json")
old={}
for rel, h in manifest(base/"sealed_before.sha256").items():
    p=Path(rel)
    assert digest(p)==h
    files=json.loads(p.read_text())["files"]
    assert all(digest(p.parent/f["path"]) == f["sha256"] for f in files)
    old[p.parent.parent.name]={"files":len(files),"sha256":h}
pid=subprocess.run(["ps","-p","199183","-o","pid=,lstart=,comm="],capture_output=True,text=True,check=True).stdout.strip()
assert "199183" in pid and "03:59:22" in pid
print(json.dumps({"host":platform.node(),"architecture":platform.machine(),"protected_archives":old,
    "test_run_seals":sealed,"candidate_files_verified":len(pinned),"viewer":pid,
    "boot_id_at_close":Path("/proc/sys/kernel/random/boot_id").read_text().strip()},indent=2))
