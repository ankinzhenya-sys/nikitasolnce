"""Cross-symbol test, June-November 2026. All decisions use prior closed bars."""
import calendar
from datetime import datetime, timezone
import json
from universe import ROOT, ALL, NEW, MONTHS
from study import aggregate, read_months, portfolio
from strategy import trend, btc_trend, natr, quality, signal, swing_stop, Bar
from execution import Rules, Position
from funding import prepare, credit
from grid_study import summarize
from pathlib import Path
import csv

def find(b,btc,begin,widths):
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
        # A fill requires a new five-minute extreme. Used only to skip
        # evaluation of signals that could never have executed.
        if not (all(r.high<x.high for r in b[i-5:i]) if d==1 else
                all(r.low>x.low for r in b[i-5:i])):
            continue
        if i//5!=last:
            last=i//5
            n=natr(f[last-100:last])
        if n<.5:
            continue
        for width in widths:
            sig=signal(b[i-width:i],d,2,False,hours,btc[i//60])
            if not sig or sig.score<80 or d*((x.high if d==1 else x.low)-sig.entries[0])<0:
                continue
            if quality(b[i-width-2:i],d,sig.level)['three']:
                yield i,d,width,sig,n

def extract(s,btc,months,begin,widths,tag):
    b=read_months(s,months)
    rows=[]
    for i,d,width,sig,n in find(b,btc,begin,widths):
        k=i
        while k<len(b):
            x=b[k]
            k+=1
            if (x.low<=min(sig.entries)*.985 if d==1 else x.high>=max(sig.entries)*1.015):
                break
        rows.append(dict(symbol=s,d=d,width=width,start=b[i].time,natr=n,
                         entries=sig.entries,anchor=swing_stop(b[i-60:i],d,sig.entries[0]),
                         end_sample=k==len(b),bars=[r[:5] for r in b[i:k]]))
    (ROOT/f'wide-{tag}{s}.json').write_text(json.dumps(rows))
    print(s,len(rows),flush=True)

def build(symbols,months=MONTHS,widths=(360,720,1440),tag=''):
    begin=calendar.timegm((*map(int,months[1].split('-')),1,0,0,0))
    hours=aggregate(read_months('BTCUSDT',months),60)
    btc=[btc_trend(hours[max(0,i-200):i]) for i in range(len(hours))]
    for s in symbols:
        extract(s,btc,months,begin*1000,widths,tag)


OUT=Path('reports/wide')
MODES={
    'equal':Rules(stop=1,grid=(2,3,4)),
    '235':Rules(stop=1,grid=(2,3,4),weights=(.2,.3,.5)),
    'bounded':Rules(swing=True,grid=(2,3,4)),
    'trail':Rules(stop=1,target=2,trail=.5)
}

def walk(e,r):
    d=e['d']
    if r.swing:
        if e['anchor'] is None:
            return
        # Require the swing distance to fit the band before any entry.
        if not all(.004<=d*(1-e['anchor']/p)<=.012 for p in e['entries']):
            return
    p=Position.open(Bar(*e['bars'][0]),d,e['entries'],r,e['anchor'])
    payments=[]
    for row in e['bars']:
        x=Bar(*row)
        if x.time>e['start'] and x.time%3600000==0:
            payments.append((x.time,p.qty))
        if p.step(x):
            break
    if not p.reason and not e['end_sample']:
        raise ValueError('Short cache')
    net=p.pnl if p.reason else p.mark(x.close)
    return dict(symbol=e['symbol'],side=d,start=e['start'],end=x.time,
                nominal=p.nominal,qty_payments=payments,natr=e['natr'],risk=p.risk,
                stop_pct=abs(1-(e['anchor'] if r.swing else p.avg*(1-d*.01))/p.avg)*100,
                tp1=p.half,hits=p.hits or int(p.half),minutes=p.age,reason=p.reason or 'open',
                gross=net+p.fees+p.slippage,fees=p.fees,slippage=p.slippage,pre_funding=net)

def apply_funding(row,table):
    cash=0
    count=0
    for t,qty in row.pop('qty_payments'):
        pair=(row['symbol'],t)
        if pair in table:
            cash+=credit(row['side'],qty,*table[pair])
            count+=1
    row.update(funding_events=count,funding=cash,net=row['pre_funding']+cash)
    row['net_R']=row['net']/row['risk']

def write(name,rows):
    with open(OUT/name,'w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)

def run(symbols=ALL,widths=(360,720,1440),tag=""):
    OUT.mkdir(exist_ok=True,parents=True)
    stats=[]
    ledger=[]
    events=[e for s in symbols for e in json.loads((ROOT/f'wide-{tag}{s}.json').read_text())]
    paths={}
    for width in widths:
        for name,r in MODES.items():
            paths[width,name]=[trade for e in events if e['width']==width and (trade:=walk(e,r))]
    table=prepare({(row['symbol'],t) for group in paths.values() for row in group
                   for t,_ in row['qty_payments']})
    cohorts=[('all',symbols),('new',NEW),('prior',ALL[35:])] if symbols==ALL else [('new',symbols)]
    for (width,name),raw in paths.items():
        for row in raw:
            apply_funding(row,table)
        for group,allowed in cohorts:
            rows=portfolio([row for row in raw if row['symbol'] in allowed])
            stats.append(dict(width=width,mode=name,group=group,
                              symbols=len(set(r['symbol'] for r in rows)),
                              settlements=sum(r['funding_events'] for r in rows),
                              funding=round(sum(r['funding'] for r in rows),7),
                              **summarize(rows)))
            if group==cohorts[0][0]:
                ledger.extend(dict(width=width,mode=name,**r) for r in rows)
                print(width,name,len(rows),stats[-1]['net'])
    # Exploratory UTC half-days. Apply before position selection so an
    # excluded trade cannot block a subsequent qualifying entry.
    halves=[]
    afternoon=[]
    for (width,name),raw in paths.items():
        for label,allowed in cohorts:
            for hour in (0,12):
                subset=[r for r in raw if r['symbol'] in allowed
                        and (r['start']//3600000)%24//12==hour//12]
                selected=portfolio(subset)
                if hour==12 and name=='trail' and width==360 and label==cohorts[0][0]:
                    afternoon.extend(dict(**r,stress_net=r['net']-2*r['slippage']) for r in selected)
                halves.append(dict(width=width,mode=name,group=label,utc_start=hour,
                                   **summarize(selected)))
    write(tag+'halves.csv',halves)
    if afternoon:
        write(tag+'afternoon.csv',afternoon)
    sessions=[]
    for width,name in paths:
        for period in (0,6,12,18):
            group=[r for r in ledger if r['width']==width and r['mode']==name
                   and datetime.fromtimestamp(r['start']/1000,timezone.utc).hour//6==period//6]
            sessions.append(dict(width=width,mode=name,hour_utc=period,**summarize(group)))
    write(tag+'sessions.csv',sessions)
    write(tag+'results.csv',stats)
    write(tag+'trades.csv',ledger)
    write(tag+'symbols.csv',[dict(symbol=s,group='new' if s in NEW else 'prior',
                              **summarize([r for r in ledger if r['symbol']==s
                                      and r['width']==360 and r['mode']=='equal'])) for s in symbols])

if __name__=='__main__':
    from universe import fetch
    fetch()
    build(ALL)
    run()
