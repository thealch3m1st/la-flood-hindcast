import sys, os, pandas as pd, requests, io, time
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
sys.path.insert(0, str(OCEAN / "scripts"))
B='https://sensors.erddap.caloos.org/erddap/tabledap'
OUT=str(OCEAN / "chem" / "caloos"); os.makedirs(OUT,exist_ok=True)
DS={
 'newport-pier-automated-shore-sta':(['sea_water_practical_salinity','sea_water_practical_salinity_ctd','sea_water_temperature','sea_water_temperature_seafet','sea_water_ph_reported_on_total_scale_seafet_external','sea_water_ph_reported_on_total_scale_seafet_salinity_corrected','sea_water_turbidity_eco','mass_concentration_of_oxygen_in_sea_water_ctd','mass_concentration_of_chlorophyll_in_sea_water_eco','fractional_saturation_of_oxygen_in_sea_water_ctd'],'2013-01-01','2026-12-03'),
 'santa-monica-pier-automated-shor':(['sea_water_practical_salinity','sea_water_temperature','sea_water_turbidity_eco','mass_concentration_of_chlorophyll_in_sea_water_eco'],'2005-06-01','2026-12-03'),
 'mini-mooring-deployment-off-oran':(['sea_water_practical_salinity','sea_water_temperature','sea_water_ph_reported_on_total_scale_external','sea_water_turbidity','mass_concentration_of_oxygen_in_sea_water','mass_concentration_of_chlorophyll_in_sea_water','sea_water_pressure'],'2023-05-01','2026-12-03'),
 'san-pedro-basin-ddt-mooring':(['sea_water_practical_salinity','sea_water_temperature','moles_of_oxygen_per_unit_mass_in_sea_water','sea_water_pressure_due_to_sea_water_ctd','sea_water_speed'],'2024-09-01','2025-03-20'),
 'mini-mooring-deployment-off-sant':(['sea_water_practical_salinity','sea_water_temperature','sea_water_ph_reported_on_total_scale_external'],'2026-05-01','2026-06-20'),
}
for ds,(vars,a,b) in DS.items():
    ya,yb=int(a[:4]),int(b[:4]); fr=[]
    for y in range(ya,yb+1):
        t0=max(a,f'{y}-01-01'); t1=min(b,f'{y+1}-01-01')
        if t0>=t1: continue
        q='time,z,'+','.join(vars)+f'&time%3E={t0}T00:00:00Z&time%3C={t1}T00:00:00Z&orderByMean(%22time/1hour,z%22)'
        for k in range(3):
            try:
                r=requests.get(f'{B}/{ds}.csv?{q}',timeout=400)
                if r.status_code==200: fr.append(pd.read_csv(io.StringIO(r.text),skiprows=[1])); break
                elif r.status_code==404: break
            except Exception as e: time.sleep(3)
        print(ds,y,len(fr[-1]) if fr else 0,flush=True)
    if fr: pd.concat(fr).to_csv(f'{OUT}/{ds}_hourly.csv',index=False)
print('DONE')
