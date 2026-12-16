"""Chronological research, USDT perpetuals. No order routing."""
import calendar, csv, io, zipfile, json
from typing import NamedTuple
from pathlib import Path
from statistics import median
from alts import EXTRA, WATCH, ROOT, download, ThreadPoolExecutor
from bot import aggregate, check, MINUTE
from strategy import trend, btc_trend, signal, natr
from execution import Rules, Position
from research import month

MONTHS=['2025-12']+['2026-%02d'%i for i in range(1,12)]
SYMS=EXTRA+WATCH
OUT=Path('reports/hold')

class Candle(NamedTuple):
    time:int
    high:float
    low:float
    close:float
    volume:float
    opening:float
    count:int
    buy:float

def read_months(s,months=MONTHS):
    bars=[]
    for m in months:
        y,k=map(int,m.split('-'))
        start=calendar.timegm((y,k,1,0,0,0))*1000
        with zipfile.ZipFile(ROOT/f'{s}-1m-{m}.zip') as z:
            with z.open(z.namelist()[0]) as stream:
                for r in csv.reader(io.TextIOWrapper(stream)):
                    if r[0]=='open_time':
                        continue
                    if int(r[0])!=start:
                        raise ValueError((s,m,start,r[0]))
                    bars.append(Candle(start,*map(float,(r[2],r[3],r[4],r[7],r[1])),int(r[8]),float(r[10])))
                    start+=MINUTE
        if start!=calendar.timegm((y+(k==12),k%12+1,1,0,0,0))*1000:
            raise ValueError(m)
    check(bars,MINUTE)
    return bars

def patterns(prev,x,d):
    if not x.volume or x.volume*10<sum(a.volume for a in prev) or x.count*10<sum(a.count for a in prev):
        return []
    if (x.buy if d==1 else x.volume-x.buy)<.6*x.volume:
        return []
    hi=max(a.high for a in prev)
    lo=min(a.low for a in prev)
    kinds=[]
    if (x.close>hi if d==1 else x.close<lo):
        kinds.append('break')
    if (x.low<lo<x.close if d==1 else x.high>hi>x.close):
        kinds.append('reclaim')
    return kinds

def setups(b,btc,legacy=False):
    h,f=aggregate(b,60),aggregate(b,5)
    vol=sum(x.volume for x in b[:1440])
    start=month(1)
    activity=0
    for i in range(1440,len(b)):
        x=b[i]
        total=vol
        vol+=x.volume-b[i-1440].volume
        if x.time<start:
            continue
        if i%60==0:
            hours=h[i//60-100:i//60]
            d=trend(hours)
        if not d or total<=50e6:
            continue
        j=i//5
        if j!=activity:
            activity=j
            n=natr(f[j-100:j])
        if n<.5:
            continue
        if (d*(b[i-1].close-b[i-5].close)>0 and
            (all(a.high<x.high for a in b[i-5:i]) if d==1 else all(a.low>x.low for a in b[i-5:i]))):
            sig=signal(b[i-180:i],d,2,False,hours,btc[i//60])
            if sig and sig.score>=80:
                yield i,d,'grid',sig.entries,n
        if legacy and n>=.7:
            for kind in patterns(b[i-21:i-1],b[i-1],d):
                yield i,d,kind,(x.opening,)*3,n

def trades(s,b,btc,legacy=False):
    for i,d,kind,prices,n in setups(b,btc,legacy):
        for hold in (5,0):
            p=Position.open(b[i],d,prices,Rules(hold=hold))
            if p is None:
                continue
            end=month(7) if b[i].time<month(7) else month(12)
            for k in range(i,len(b)):
                if b[k].time>=end:
                    break
                x=b[k]
                if p.step(x):
                    break
            yield dict(symbol=s,start=b[i].time,end=x.time,kind=kind,hold=hold,
                       natr=n,side=d,legs=len(p.fills),average=p.avg,minutes=p.age,
                       tp1=p.half,reason=p.reason or 'open',gross=p.gross,fees=p.fees,
                       slip=p.slippage,net=p.pnl if p.reason else p.mark(x.close))

def build(legacy=False):
    h=aggregate(read_months('BTCUSDT'),60)
    btc=[btc_trend(h[max(0,i-200):i]) for i in range(len(h))]
    for s in SYMS:
        rows=list(trades(s,read_months(s),btc,legacy))
        (ROOT/(s+'.json')).write_text(json.dumps(rows))
        print(s,len(rows),flush=True)

def portfolio(rows):
    pending=[]
    busy={}
    day=None
    pnl=0
    kept=[]
    for r in sorted(rows,key=lambda a:(a['start'],a['symbol'])):
        t,s=r['start'],r['symbol']
        if t//86400000!=day:
            day=t//86400000
            pnl=0
            halted=False
        for x in sorted(pending,key=lambda a:a['end']):
            if x['end']<t and x['end']//86400000==day and x['reason']!='open':
                pnl+=x['net']
                halted=halted or pnl<=-1
        pending=[x for x in pending if x['end']>=t]
        if halted or busy.get(s,0)>=t:
            continue
        busy[s]=r['end']
        pending.append(r)
        kept.append(r)
    return kept

def report():
    OUT.mkdir(exist_ok=True,parents=True)
    data=[x for s in SYMS for x in json.loads((ROOT/(s+'.json')).read_text())]
    with open(OUT/'summary.csv','w',newline='') as stream:
        writer=csv.writer(stream,lineterminator='\n')
        writer.writerow('period kind hold trades skipped open wins tp1 median_minutes max_minutes gross net dd'.split())
        for label,beg,end in [('train',1,7),('test',7,12)]:
            for kind in ('grid','break','reclaim'):
                for hold in (5,0):
                    raw=[r for r in data if month(beg)<=r['start']<month(end)
                         and r['hold']==hold and r['kind']==kind]
                    rows=portfolio(raw)
                    if not rows:
                        continue
                    cash=peak=dd=0
                    for x in sorted(rows,key=lambda a:a['end']):
                        cash+=x['net']
                        peak=max(peak,cash)
                        dd=max(dd,peak-cash)
                    result=[label,kind,hold,len(rows),len(raw)-len(rows),
                            sum(x['reason']=='open' for x in rows),
                            sum(x['net']>0 and x['reason']!='open' for x in rows),
                            sum(x['tp1'] for x in rows),median(x['minutes'] for x in rows),
                            max(x['minutes'] for x in rows),round(sum(x['gross'] for x in rows),5),
                            round(cash,5),round(dd,5)]
                    writer.writerow(result)
                    print(*result)
                    if kind=='grid':
                        with open(OUT/f'{label}-{hold}.csv','w',newline='') as f:
                            w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
                            w.writeheader()
                            w.writerows(rows)

if __name__=='__main__':
    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(download,[f'{s}-1m-{m}.zip' for s in ('BTCUSDT',)+SYMS for m in MONTHS]))
    import sys
    build(legacy='--legacy' in sys.argv)
    report()
