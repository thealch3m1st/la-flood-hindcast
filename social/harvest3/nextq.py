import re,sys,json
# print next_token for given raw tag
for t in sys.argv[1:]:
    s=open(f'raw_{t}.txt').read(); m=re.search(r'"next_token":"([a-z0-9]+)"',s); print(t,m.group(1) if m else None)
