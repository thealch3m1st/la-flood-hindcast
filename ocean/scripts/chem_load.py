import pandas as pd, numpy as np
from pathlib import Path
import os
ROOT = Path(os.environ.get("FH_ROOT", Path(__file__).resolve().parents[2]))
OCEAN = ROOT / "ocean"
R=str(OCEAN)
def _l(name):
    d=pd.read_csv(f'{R}/chem/caloos/{name}_hourly.csv',parse_dates=['time']); d['time']=d['time'].dt.tz_localize(None)
    return d
def load_chem():
    out={}
    n=_l('newport-pier-automated-shore-sta'); n=n.groupby('time').mean(numeric_only=True)
    N=pd.DataFrame({'sal':n['sea_water_practical_salinity_ctd'].fillna(n['sea_water_practical_salinity']),
        'temp':n['sea_water_temperature'].fillna(n['sea_water_temperature_seafet']),
        'pH':n['sea_water_ph_reported_on_total_scale_seafet_external'],'pH_sc':n['sea_water_ph_reported_on_total_scale_seafet_salinity_corrected'],
        'DO':n['mass_concentration_of_oxygen_in_sea_water_ctd'],'DOsat':n['fractional_saturation_of_oxygen_in_sea_water_ctd'],'turb':n['sea_water_turbidity_eco'],'chl':n['mass_concentration_of_chlorophyll_in_sea_water_eco']})
    s=_l('santa-monica-pier-automated-shor').groupby('time').mean(numeric_only=True)
    SM=pd.DataFrame({'sal':s['sea_water_practical_salinity'],'temp':s['sea_water_temperature'],'turb':s['sea_water_turbidity_eco'],'chl':s['mass_concentration_of_chlorophyll_in_sea_water_eco']})
    o=_l('mini-mooring-deployment-off-oran').groupby('time').mean(numeric_only=True)
    OC=pd.DataFrame({'sal':o['sea_water_practical_salinity'],'temp':o['sea_water_temperature'],'pH':o['sea_water_ph_reported_on_total_scale_external'],'DO':o['mass_concentration_of_oxygen_in_sea_water'],'turb':o['sea_water_turbidity'],'chl':o['mass_concentration_of_chlorophyll_in_sea_water']})
    # QC ranges (no QC flags pulled; crude plausibility limits)
    lim={'sal':(15,37),'temp':(8,30),'pH':(7.0,8.7),'pH_sc':(7.0,8.7),'DO':(0,14),'DOsat':(0,2.5),'turb':(0,2000),'chl':(0,300)}
    for D in (N,SM,OC):
        for c in D.columns:
            if c in lim: D.loc[(D[c]<lim[c][0])|(D[c]>lim[c][1]),c]=np.nan
    return {'newport':N,'smpier':SM,'ocmoor':OC}
if __name__=='__main__':
    C=load_chem()
    for k,D in C.items():
        print(k,D.index.min(),D.index.max(),len(D)); print(D.describe().T[['count','mean','std','min','max']].round(2).to_string())
        print(D.loc['2026-11-27':'2026-12-02 21:00'].resample('6h').mean().round(2).to_string())
