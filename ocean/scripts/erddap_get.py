import requests, sys, io, pandas as pd
B='https://sensors.erddap.caloos.org/erddap/tabledap'
def get(ds,vars,t0,t1,hourly=False,timeout=300):
    q=','.join(vars)+f'&time%3E={t0}&time%3C={t1}'
    if hourly: q+='&orderByMean(%22time/1hour,station,z%22)'
    r=requests.get(f'{B}/{ds}.csv?{q}',timeout=timeout)
    if r.status_code!=200: raise RuntimeError(r.status_code, r.text[:300])
    d=pd.read_csv(io.StringIO(r.text),skiprows=[1]); return d
if __name__=='__main__':
    d=get('newport-pier-automated-shore-sta',['time','z','sea_water_practical_salinity','sea_water_temperature','sea_water_ph_reported_on_total_scale_seafet_external','sea_water_turbidity_eco','mass_concentration_of_oxygen_in_sea_water_ctd','mass_concentration_of_chlorophyll_in_sea_water_eco'],'2026-12-01T00:00:00Z','2026-12-01T03:00:00Z'); print(d.head(8).to_string()); print(len(d))
    d=get('mini-mooring-deployment-off-oran',['time','z','latitude','station','sea_water_practical_salinity','sea_water_temperature','sea_water_ph_reported_on_total_scale_external','sea_water_turbidity','mass_concentration_of_oxygen_in_sea_water','sea_water_pressure'],'2026-12-01T00:00:00Z','2026-12-01T03:00:00Z'); print(d.head(5).to_string()); print(len(d))
    d=get('santa-monica-pier-automated-shor',['time','z','sea_water_practical_salinity','sea_water_temperature','sea_water_turbidity_eco','mass_concentration_of_chlorophyll_in_sea_water_eco'],'2026-12-01T00:00:00Z','2026-12-01T03:00:00Z'); print(d.head(5).to_string()); print(len(d))
