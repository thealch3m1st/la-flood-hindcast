import json,sys
r=json.load(open('reps.json'))
s=int(sys.argv[1])
for x in r[s*12:(s+1)*12]:
    tg=x.get('tg') or {}
    print(f"#{x['idx']} {x['time'][5:16]}Z @{x['author'][:14]} {x['media_types'][:1]}{len(x.get('vis_dups',[]))+len(x.get('reposts',[]))} [{tg.get('prec','-')}:{tg.get('loc','')[:40]}] {x['text'][:105]}")
