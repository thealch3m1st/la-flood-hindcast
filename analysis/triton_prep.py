# Runs in post container: Bell no-drain/no-pump TRITON case from the same inputs as swe_inertial (tier 0 pump 0).
import numpy as np, json, os
D="/data"; O=f"{D}/triton/case_bell"; os.makedirs(O,exist_ok=True)
M=json.load(open(f"{D}/inputs/bell_meta.json")); I=np.load(f"{D}/inputs/bell.npz")
z=(np.cumsum(I["zq_delta"].astype(np.int32),axis=1).astype(np.uint16)/200.0+float(I["zmin"])).astype(np.float32)
nod=I["nodata"].astype(bool); print("nodata cells",int(nod.sum()))
tr=M["transform"]; ny,nx=z.shape; x0=tr[2]; y0=tr[5]+tr[4]*ny
z=z.copy(); z[nod]=-9999
hdr=f"ncols {nx}\nnrows {ny}\nxllcorner {x0}\nyllcorner {y0}\ncellsize {tr[0]}\nNODATA_value -9999\n"
with open(f"{O}/bell.dem","w") as f: f.write(hdr); np.savetxt(f,z,fmt="%.3f")
R=I["rain"]; nz=R.shape[1]*R.shape[2]
zone=(I["rii"][:,None]*R.shape[2]+I["rjj"][None,:]).astype(np.int32)
with open(f"{O}/bell.rmap","w") as f: np.savetxt(f,zone,fmt="%d")
c=M["assumptions"]["runoff_coeff"]
with open(f"{O}/bell.roff","w") as f:
    f.write("% Time(hr) Runoff(mm/hr) per zone; MRMS x runoff_coeff, piecewise-constant 15-min\n")
    for k in range(R.shape[0]):
        v=",".join(f"{x:.4f}" for x in (R[k].ravel()*c))
        f.write(f"{k*0.25:.4f},{v}\n{k*0.25+0.2499:.4f},{v}\n")
cfg=f'''dem_filename="case_bell/bell.dem"
output_folder="case_bell/out"
input_format=ASC
outfile_pattern="%s/%s/%s_%02d_%02d"
output_format=ASC
output_option=SEQ
num_sources=0
hydrograph_filename=""
src_loc_file=""
n_infile=""
const_mann={M["assumptions"]["manning_n"]}
num_runoffs={nz}
runoff_filename="case_bell/bell.roff"
runoff_map="case_bell/bell.rmap"
num_extbc=0
extbc_dir=""
extbc_file=""
observation_loc_file=""
time_series_flag=0
print_option=h
max_value_print_option=h
sim_start_time=0
sim_duration=93600
checkpoint_id=0
time_increment_fixed=0
time_step=0.01
print_interval=3600
print_observation=3600
it_print=20000
h_infile=""
qx_infile=""
qy_infile=""
it_count=0
courant=0.5
hextra=0.001
gpu_direct_flag=0
domain_decomposition=static
factor_interval_domain_decomposition=2
open_boundaries=1
'''
open(f"{O}/bell.cfg","w").write(cfg); print("TRITON_PREP_OK",nz,ny,nx)
