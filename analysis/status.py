# Runs in a small container next to the solver; every 5 s writes /data/viewer/data/status.json for the viewer's Run progress panel.
import os, re, json, time, glob, subprocess, datetime as dtm
D="/data"; OUT=f"{D}/viewer/data/status.json"; SIMH=26.0
ORDER=[("bell",2,0.5,"mrms"),("nlb",2,0.5,"mrms"),("bell",1,0.5,"mrms"),("nlb",1,0.5,"mrms"),("bell",2,0,"mrms"),("bell",2,1,"mrms"),("bell",1,0,"mrms"),("bell",1,1,"mrms"),("bell",0,0,"mrms")]
LINE=re.compile(r"t=\s*([\d.]+) h\s+dt=([\d.]+)\s+hmax=([\d.]+)\s+steps=(\d+)\s+wall=(\d+)s")
def tail(p,n=8):
    try:
        with open(p,"rb") as f: f.seek(0,2); sz=f.tell(); f.seek(max(0,sz-6000)); return f.read().decode(errors="replace").splitlines()[-n:]
    except Exception: return []
def gpu():
    try:
        o=subprocess.run(["nvidia-smi","--query-gpu=name,utilization.gpu,temperature.gpu,power.draw","--format=csv,noheader,nounits"],capture_output=True,text=True,timeout=5).stdout.strip()
        n,u,t,p=[x.strip() for x in o.split(",")]; return dict(name=n,util_pct=u,temp_c=t,power_w=p)
    except Exception as e: return dict(error=str(e)[:80])
def ctr():
    try: return subprocess.run(["sh","-c","ls /proc >/dev/null"],timeout=2) and None
    except Exception: return None
while True:
    try:
        ra="\n".join(tail(f"{D}/logs/run_all.log",400)); scen=[]
        for d,t,p,r in ORDER:
            name=f"{d}_t{t}_p{int(p*100)}_{r}"; rd=f"{D}/runs/{name}"; st="queued"; info=dict(name=name,domain=d,tier=t,pump_pct=int(p*100),rain=r)
            log=f"{rd}/log.txt"; lt=tail(log,6)
            if os.path.exists(f"{rd}/run.json"):
                j=json.load(open(f"{rd}/run.json")); st="done"; info.update(sim_h=j["sim_hours"],pct=100.0,wall_s=round(j["wall_s"]),mass_error_m3=round(j["mass_error_m3"],2),steps=j["steps"])
            elif os.path.exists(log):
                m=[LINE.search(x) for x in lt]; m=[x for x in m if x]
                if any("Traceback" in x or "Error" in x for x in tail(log,40)) or re.search(rf"=== runs/{name} end .* rc=[1-9]",ra): st="failed"
                else: st="running"
                if m:
                    th=float(m[-1].group(1)); w=float(m[-1].group(5)); info.update(sim_h=th,pct=round(100*th/SIMH,1),wall_s=round(w),dt_s=float(m[-1].group(2)),hmax_m=float(m[-1].group(3)),
                        eta_s=round(w*(SIMH-th)/th) if th>0 and st=="running" else None,sim_time_pst=(dtm.datetime(2026,12,1,4)+dtm.timedelta(hours=th)).strftime("%b %-d %-I:%M %p PST"))
                else: info.update(sim_h=0,pct=0)
            info["status"]=st; info["log_tail"]=lt[-4:]; scen.append(info)
        tr=tail(f"{D}/logs/triton_bell.log",6); trs="done" if os.path.exists(f"{D}/triton/case_bell/out") and any("real" in x for x in tr) else ("running" if tr else "not started")
        if any("rror" in x for x in tr): trs="failed"
        S=dict(updated_utc=dtm.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),storm_window="Dec 1 4:00 AM – Dec 2 6:00 AM PST (26 h)",gpu=gpu(),scenarios=scen,
               all_done="ALL_DONE" in ra,triton=dict(status=trs,log_tail=tr[-4:]),post=dict(log_tail=tail(f"{D}/logs/post.log",3)))
        tmp=OUT+".tmp"; json.dump(S,open(tmp,"w")); os.replace(tmp,OUT)
    except Exception as e:
        print("status err",e,flush=True)
    time.sleep(5)
