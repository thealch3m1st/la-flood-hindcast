#!/usr/bin/env bash
for u in \
"https://earthquake.usgs.gov/fdsnws/event/1/count?format=geojson&minmagnitude=4&latitude=34.05&longitude=-118.25&maxradiuskm=100&starttime=1995-01-01&endtime=2026-12-03" \
"https://service.iris.edu/fdsnws/station/1/query?net=CI&sta=PAS,PFO,SBC,LLS,LGB&level=station&format=text" \
"https://service.scedc.caltech.edu/fdsnws/station/1/query?net=CI&level=station&format=text&minlat=33.3&maxlat=34.2&minlon=-119.0&maxlon=-117.6&channel=BH?" \
"https://thredds.cdip.ucsd.edu/thredds/dodsC/cdip/realtime/028p1_rt.nc.dds" \
"https://thredds.cdip.ucsd.edu/thredds/dodsC/cdip/archive/028p1/028p1_d01.nc.dds" \
"https://www.ndbc.noaa.gov/data/historical/stdmet/46222h2019.txt.gz" \
"https://www.ndbc.noaa.gov/data/realtime2/46404.dart" \
"https://www.ndbc.noaa.gov/data/realtime2/46411.dart" \
"https://waterservices.usgs.gov/nwis/dv/?format=rdb&sites=11103000&parameterCd=00060&startDt=2024-02-01&endDt=2024-02-10" \
"https://data.pmel.noaa.gov/pmel/erddap/index.html" \
"https://sccoos.org/data/" ; do echo "$(curl -s -m 25 -o /dev/null -w '%{http_code} %{size_download}' "$u") $u"; done
