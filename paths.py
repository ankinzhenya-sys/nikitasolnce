"""Rebuild full price windows for the three-touch comparison, outside Git."""
import json
from experiments import SYMS, ROOT, MONTHS, BLIND, read_months, generate, aggregate, btc_trend, calendar
from history import download,ThreadPoolExecutor

SPRING=[f'2025-{m:02}' for m in range(2,7)]

def collect(label,months):
    begin=calendar.timegm((*map(int,months[1].split('-')),1,0,0,0))*1000
    rebuild=label=='spring' or any(not (ROOT/f"abc-{label=='autumn'}-{s}.json").exists() for s in SYMS)
    if rebuild:
        h=aggregate(read_months('BTCUSDT',months),60)
        btc=[btc_trend(h[max(0,i-200):i]) for i in range(len(h))]
    for s in SYMS:
        b=read_months(s,months)
        if rebuild:
            candidates=generate(s,b,btc,begin)
        else:
            candidates=json.loads((ROOT/f"abc-{label=='autumn'}-{s}.json").read_text())
        rows=[]
        for e in candidates:
            if e['width']!=360 or not e['flags']['three']:
                continue
            i=(e['start']-b[0].time)//60000
            assert b[i].time==e['start']
            # Keep entire remaining month(s) available for longer exits.
            # Cache a path through the first adverse move of at least 3%.
            k=i
            while k<len(b):
                x=b[k]
                k+=1
                if (x.low<=min(e['entries'])*.97 if e['d']==1 else x.high>=max(e['entries'])*1.03):
                    break
            rows.append(dict(symbol=s,start=e['start'],d=e['d'],entries=e['entries'],
                       prev=[x[:5] for x in b[i-362:i]],bars=[x[:5] for x in b[i:k]],at_end=k==len(b)))
        (ROOT/f'paths-{label}-{s}.json').write_text(json.dumps(rows))
        print(label,s,len(rows),flush=True)

if __name__=='__main__':
    ROOT.mkdir(exist_ok=True)
    for label,months in [('main',MONTHS),('autumn',BLIND),('spring',SPRING)]:
        with ThreadPoolExecutor(5) as pool:
            list(pool.map(download,[f'{s}-1m-{m}.zip' for s in ('BTCUSDT',)+SYMS for m in months]))
        collect(label,months)
