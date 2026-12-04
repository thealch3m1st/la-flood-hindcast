"""Summarise v3 media scoring -> v3_summary.json (+ markdown). Aggregates only."""
import pandas as pd, numpy as np, json
import os,sys
R=sys.argv[1] if len(sys.argv)>1 else "res"
runs=["la_t2_p0_mrms_bw","la_t2_p50_mrms_bw","la_t2_p50_mrms_nobw"]
v3=pd.read_csv(sys.argv[2] if len(sys.argv)>2 else "flood_media_v3.csv")
D={r:pd.read_csv(f"{R}/{r}_media_v3.csv") for r in runs}
def rate(s,col="hit"): return dict(n=int(len(s)),hits=int(s[col].sum()),rate=round(float(s[col].mean()),3) if len(s) else None,weighted=round(float((s.weight*s[col]).sum()/s.weight.sum()),3) if len(s) else None)
S={"media_rows_v3":int(len(v3)),"new_in_v3":int(v3.new_in_v3.sum()),"newly_placed_from_v2_unplaced":int(v3.placed_in_v3.sum())}
nv=v3[v3.new_in_v3==1]
S["new_by_confidence"]=nv.location_confidence.value_counts().to_dict(); S["new_by_evidence"]=nv.evidence.value_counts().to_dict()
S["placed_by_confidence"]=v3[v3.placed_in_v3==1].location_confidence.value_counts().to_dict()
S["new_scored"]=int(D[runs[0]].new_in_v3.sum()); S["placed_scored"]=int(D[runs[0]].placed_in_v3.sum())
S["runs"]={}
for r in runs:
    d=D[r]; f=d[d.evidence=="flood"].copy(); f["strict"]=(f.wet_frac_10cm_by_t30>=0.10).astype(int)
    old=f[(f.new_in_v3==0)&(f.placed_in_v3==0)]; new=f[f.new_in_v3==1]; pl=f[f.placed_in_v3==1]; np_=f[(f.new_in_v3==1)|(f.placed_in_v3==1)]
    o=dict(all_flood=rate(f),old_v2=rate(old),new=rate(new),newly_placed=rate(pl),new_plus_placed=rate(np_),
        hit_anytime=dict(all=round(float(f.hit_anytime.mean()),3),old=round(float(old.hit_anytime.mean()),3),new=round(float(new.hit_anytime.mean()),3)),
        strict_wet_frac_ge_10pct=dict(all=round(float(f.strict.mean()),3),old=round(float(old.strict.mean()),3),new=round(float(new.strict.mean()),3)),
        median_wet_frac=dict(old=round(float(old.wet_frac_10cm_by_t30.median()),3),new=round(float(new.wet_frac_10cm_by_t30.median()),3)),
        by_conf={c:dict(all=rate(f[f.conf==c]),new=rate(new[new.conf==c])) for c in ["high","med","low"]},
        by_area={a:dict(n=int(len(g)),hits=int(g.hit.sum()),new_n=int((g.new_in_v3==1).sum()),new_hits=int(g[g.new_in_v3==1].hit.sum())) for a,g in f.groupby("area") if len(g)>=3 or (g.new_in_v3==1).any()},
        non_flood_evidence={ev:dict(n=int(len(g)),sim_wet_by_t30=int(g.hit.sum()),median_sim_depth_win_max_m=round(float(g.sim_depth_win_max_m.median()),2)) for ev,g in d[d.evidence!="flood"].groupby("evidence")},
        misses_new=[dict(id=i.split('_',1)[0]+"_"+i.split('_',1)[1][-6:],loc=l[:60],conf=c,hmax_m=h,first10cm_min=t) for i,l,c,h,t,hit in zip(new.report_id,new["loc"],new.conf,new.hmax_in_radius_m,new.first10cm_min_after_t0,new.hit) if not hit])
    S["runs"][r]=o
# depth
bins={"<0.1m":(0,0.1),"0.1-0.3m":(0.1,0.3),"0.3-0.6m":(0.3,0.6),"0.6-1.0m":(0.6,1.0),">1.0m":(1.0,2.0)}
vv=v3.set_index("report_id")
def obs(i):
    r=vv.loc[i]
    if pd.notna(r.depth_lo_m) and pd.notna(r.depth_hi_m): return float(r.depth_lo_m),float(r.depth_hi_m)
    return bins.get(r.depth_bin,(np.nan,np.nan))
S["depth"]={}
for r in runs:
    d=D[r]; d=d[(d.evidence=="flood")&(d.timed==1)].copy(); d["lo"],d["hi"]=zip(*[obs(i) for i in d.report_id]); d=d.dropna(subset=["lo"]); d["mid"]=(d.lo+d.hi)/2
    hm=d[d.conf.isin(["high","med"])]
    S["depth"][r]=dict(n_with_obs_depth=int(len(d)),n_high_med=int(len(hm)),median_ratio_sim_max_over_obs_mid_high_med=round(float(np.median(hm.sim_depth_win_max_m/hm.mid)),2),median_sim_max_high_med=round(float(hm.sim_depth_win_max_m.median()),2),
        median_sim_p50_cells_high_med=round(float(hm.sim_depth_win_p50_m.median()),3),spearman_obs_vs_sim_max_high_med=round(float(hm[["mid","sim_depth_win_max_m"]].corr(method="spearman").iloc[0,1]),2),
        sim_under_pct_high_med=round(float((hm.sim_depth_win_max_m<hm.lo*0.8).mean()),2),sim_over_pct_high_med=round(float((hm.sim_depth_win_max_m>hm.hi*1.5+0.05).mean()),2))
t=pd.read_csv(f"{R}/{runs[0]}_deep_tiles_v3.csv"); g=t[t.nearest_report_m>1500]
S["deep_no_report_p0bw"]=dict(deep_tiles_1km=int(len(t)),without_report_within_1p5km=int(len(g)),by_area=g.groupby("area").agg(tiles=("lat","size"),km2=("km2_ge50cm","sum")).round(2).sort_values("km2",ascending=False).head(8).reset_index().to_dict("records"))
json.dump(S,open(f"{R}/v3_summary.json","w"),indent=1)
print(json.dumps(S,indent=1)[:6000])
