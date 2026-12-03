# Runs in local/flood-hindcast-la (restart unless-stopped). Every 60 s: post-process any finished run not yet posted, one at a time
# (serialised so viewer/data/index.json is never written by two processes). Hot spots -> code/post.py <dom>; LA -> la/post_la.py <run>.
import os, glob, time, subprocess, datetime as dtm
D="/data"; LOG=f"{D}/logs/post.log"
def log(s):
    with open(LOG,"a") as f: f.write(f"{dtm.datetime.utcnow():%FT%TZ} {s}\n")
log("post_watch start")
while True:
    for rd in sorted(glob.glob(f"{D}/runs/*_*")):
        rn=os.path.basename(rd)
        if rn.startswith("_") or not os.path.exists(f"{rd}/run.json") or os.path.exists(f"{rd}/.posted") or os.path.exists(f"{rd}/.post_failed"): continue
        cmd=["python","-u",f"{D}/la/post_la.py",rn] if rn.startswith("la_") else ["python","-u",f"{D}/code/post.py",rn.split("_")[0]]
        log(f"post {rn}: {' '.join(cmd)}"); t=time.time()
        with open(LOG,"a") as f: rc=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT).returncode
        log(f"post {rn} rc={rc} {time.time()-t:.0f}s")
        if rc==0: open(f"{rd}/.posted","w").write(dtm.datetime.utcnow().isoformat())
        else: open(f"{rd}/.post_failed","w").write(str(rc))
    time.sleep(60)
