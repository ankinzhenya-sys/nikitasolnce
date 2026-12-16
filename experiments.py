"""Price-based grid research. Build candidate histories once per sample."""
import calendar, csv, json
from pathlib import Path
from study import (SYMS, MONTHS, ROOT, read_months, aggregate, portfolio,
                   download, ThreadPoolExecutor)
from strategy import signal, trend, btc_trend, natr, quality, Bar
from execution import Rules, Position

BLIND=[f'2025-{m:02}' for m in range(7,12)]
OUT=Path('reports/abc')
EXITS=[(.3,.6,.2),(.4,.8,.25),(.5,1,.3),(.5,1.5,.4),(.7,1.5,.5),(1,2,.5)]
COSTS={'base':(5,5,5,1),'discount':(3.25,3.25,3.25,1),
       'mixed':(3.25,1.3,3.25,1),'stress':(5,5,5,3),'free':(0,0,0,0)}

def generate(s,b,btc,begin):
    h,f=aggregate(b,60),aggregate(b,5)
    vol=sum(x.volume for x in b[:1440])
    last=-1
    for i in range(1440,len(b)):
        x=b[i]
        total=vol
        vol+=x.volume-b[i-1440].volume
        if x.time<begin:
            continue
        if i%60==0:
            hours=h[i//60-100:i//60]
            d=trend(hours)
        if not d or total<=50e6 or d*(b[i-1].close-b[i-5].close)<=0:
            continue
        if not (all(a.high<x.high for a in b[i-5:i]) if d==1 else
                all(a.low>x.low for a in b[i-5:i])):
            continue
        j=i//5
        if j!=last:
            last=j
            n=natr(f[j-100:j])
        if n<.5:
            continue
        for width in (180,360):
            sig=signal(b[i-width:i],d,2,False,hours,btc[i//60])
            if not sig or sig.score<80 or d*((x.high if d==1 else x.low)-sig.entries[0])<0:
                continue
            flags=quality(b[i-362:i],d,sig.level)
            # Keep enough bars to replay all six price paths.
            paths=[Position.open(x,d,sig.entries,Rules(stop=a,target=t,trail=r)) for a,t,r in EXITS]
            k=i
            while k<len(b):
                paths=[p for p in paths if not p.step(b[k])]
                k+=1
                if not paths:
                    break
            yield dict(symbol=s,start=x.time,width=width,d=d,entries=sig.entries,
                       flags=flags,bars=[r[:5] for r in b[i:k]])

def cache(blind):
    months=BLIND if blind else MONTHS
    begin=calendar.timegm((*map(int,months[1].split('-')),1,0,0,0))*1000
    hours=aggregate(read_months('BTCUSDT',months),60)
    btc=[btc_trend(hours[max(0,i-200):i]) for i in range(len(hours))]
    for s in SYMS:
        rows=list(generate(s,read_months(s,months),btc,begin))
        (ROOT/f'abc-{blind}-{s}.json').write_text(json.dumps(rows))
        print(s,len(rows),flush=True)

FILTERS={'original':(), 'extended':(), 'three':('three',),'age':('age',),
         'bounce':('bounce',),'clear':('clear',),'shrink':('shrink',),
         'all':('three','age','bounce','clear','shrink')}

def simulate(event,exit_id,cost):
    sl,tp,trail=EXITS[exit_id-1]
    rules=Rules(*COSTS[cost],stop=sl,target=tp,trail=trail)
    bars=event['bars']
    p=Position.open(Bar(*bars[0]),event['d'],event['entries'],rules)
    for row in bars:
        x=Bar(*row)
        if p.step(x):
            break
    return dict(symbol=event['symbol'],start=event['start'],end=x.time,
                side=p.d,average=p.avg,legs=len(p.fills),minutes=p.age,
                reason=p.reason or 'open',tp1=p.half,fees=p.fees,slippage=p.slippage,
                gross=p.gross if p.reason else p.mark(x.close)+p.fees+p.slippage,
                net=p.pnl if p.reason else p.mark(x.close))

def summary(rows):
    cash=peak=dd=0
    for r in sorted(rows,key=lambda a:a['end']):
        cash+=r['net']
        peak=max(peak,cash)
        dd=max(dd,peak-cash)
    return dict(n=len(rows),wins=sum(r['net']>0 and r['reason']!='open' for r in rows),
                tp1=sum(r['tp1'] for r in rows),open=sum(r['reason']=='open' for r in rows),
                gross=round(sum(r['gross'] for r in rows),6),
                net=round(cash,6),dd=round(dd,6),
                mean=round(cash/len(rows),7) if rows else None)

def save(name,rows):
    if not rows:
        return
    with open(OUT/name,'w',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def evaluate(blind):
    OUT.mkdir(parents=True,exist_ok=True)
    tag='check' if blind else 'fit'
    events=[e for s in SYMS for e in json.loads((ROOT/f'abc-{blind}-{s}.json').read_text())]
    selection=OUT/'selection.json'
    if blind:
        selected=json.loads(selection.read_text())
        combos=list(dict.fromkeys([(3,'original'),(selected['exit'],selected['filter'])]))
    else:
        combos=[(a,b) for a in range(1,7) for b in FILTERS]
    report=[]
    for exit_id,key in combos:
        width=180 if key=='original' else 360
        group=[e for e in events if e['width']==width and all(e['flags'][f] for f in FILTERS[key])]
        for cost in COSTS:
            rows=portfolio([simulate(e,exit_id,cost) for e in group])
            result=dict(exit=exit_id,filter=key,cost=cost,**summary(rows))
            report.append(result)
            if cost=='base' and (blind or (exit_id==3 and key=='original')):
                save(f'{tag}-{key}-{exit_id}.csv',rows)
    save(tag+'.csv',report)
    if not blind:
        eligible=[r for r in report if r['cost']=='base' and r['n']>=50 and not r['open']]
        best=max(eligible,key=lambda r:r['mean'])
        selection.write_text(json.dumps(best,indent=2)+'\n')
        print('Selection for comparison only',best)
        selected_rows=portfolio([simulate(e,best['exit'],'base') for e in events
                                 if e['width']==(180 if best['filter']=='original' else 360)
                                 and all(e['flags'][f] for f in FILTERS[best['filter']])])
        save(f"fit-{best['filter']}-{best['exit']}.csv",selected_rows)
    for r in report:
        if r['cost']=='base' and (blind or r['filter']=='original' or r['exit']==3):
            print(r)

if __name__=='__main__':
    ROOT.mkdir(exist_ok=True)
    for blind in (False,True):
        with ThreadPoolExecutor(5) as pool:
            list(pool.map(download,[f'{s}-1m-{m}.zip' for s in ('BTCUSDT',)+SYMS
                                    for m in (BLIND if blind else MONTHS)]))
        cache(blind)
        evaluate(blind)
