"""Fixed chronological experiment on the public 1m sample."""
import calendar, csv
from pathlib import Path
from collections import Counter
from statistics import median, mean
from history import load,SYMBOLS,EXTRA
from bot import aggregate
from strategy import signal,btc_trend,trend,natr
from execution import Rules,Position

def month(m):
    return calendar.timegm((2026,m,1,0,0,0))*1000

def candidates(s,b,btc,confirmed=False,minimum=0):
    h,f=aggregate(b,60),aggregate(b,5)
    vol=sum(x.volume for x in b[:1440])
    begin=month(1)
    for i in range(1440,len(b)-4):
        t=b[i].time
        if t>=begin and i%60==0:
            hours=h[i//60-100:i//60]
            d=trend(hours)
        if t>=begin and i%5==0:
            activity=natr(f[i//5-100:i//5]) if minimum else 0
        if t>=begin and d and vol>50e6 and activity>=minimum:
            # A filled entry must clear all five preceding extremes.
            # Full setup and score use only bars strictly before i.
            high=b[i].high
            low=b[i].low
            if (d*(b[i-1].close-b[i-5].close)>0 and
                (all(x.high<high for x in b[i-5:i]) if d==1 else
                 all(x.low>low for x in b[i-5:i]))):
                sig=signal(b[i-180:i],d,2,False,hours,btc[i//60])
                if sig and d*((high if d==1 else low)-sig.entries[0])>=0:
                    if confirmed:
                        # Conservative next-minute trigger beyond the breakout bar.
                        if (t>=month(4) or d*(b[i].close-sig.level)<=0 or
                            b[i].volume<1.5*mean(x.volume for x in b[i-20:i])):
                            continue
                        entry=(high if d==1 else low)*(1+d*.0002)
                        sig=sig._replace(entries=(entry,)*3)
                        yield t+60000,s,d,sig,b[i+1:i+16],natr(f[i//5-100:i//5])
                    else:
                        yield t,s,d,sig,b[i:i+5],natr(f[i//5-100:i//5])
        vol+=b[i].volume-b[i-1440].volume

def run(events,begin,end,score=80,rules=Rules(hold=5),minimum=0):
    busy={}
    rows=[]
    day=0
    day_pnl=0
    pending=[]
    halted=False
    for t,s,d,sig,b,n in events:
        b=b[:rules.hold]
        if not begin<=t<end or b[-1].time>=end or sig.score<score or n<minimum:
            continue
        if t//86400000!=day:
            day=t//86400000
            day_pnl=0
            halted=False
        for finish,pnl in pending:
            if finish<t and finish//86400000==day:
                day_pnl+=pnl
        pending=[v for v in pending if v[0]>=t]
        halted=halted or day_pnl<=-1
        if t<=busy.get(s,0) or halted:
            continue
        p=Position.open(b[0],d,sig.entries,rules)
        if not p:
            continue
        for x in b:
            if p.step(x):
                break
        busy[s]=x.time
        pending.append((x.time,p.pnl))
        # Optimistic bound, even if the extreme occurred before entry.
        mfe=100*max(d*((y.high if d==1 else y.low)/p.avg-1) for y in b)
        rows.append(dict(mfe5_pct=mfe,start=t,end=x.time,symbol=s,side=d,score=sig.score,natr=n,
                         level=sig.level,legs=len(p.fills),average=p.avg,tp1=p.half,
                         reason=p.reason,gross=p.gross,fees=p.fees,slip=p.slippage,net=p.pnl))
    return sorted(rows,key=lambda x:(x['end'],x['symbol']))

def stats(rows):
    cash=peak=dd=0
    for r in rows:
        cash+=r['net']
        peak=max(peak,cash)
        dd=max(dd,peak-cash)
    return (len(rows),sum(x['net']>0 for x in rows),sum(x['tp1'] for x in rows),
            *[round(sum(x[k] for x in rows),6) for k in ('gross','fees','slip','net')],round(dd,6))

cases={'A':{},'B':dict(rules=Rules(hold=5,stop=.3,target=.7,trail=.2)),
       'C':dict(rules=Rules(hold=5,stop=.4,target=.8,trail=.3)),
       'D':dict(rules=Rules(hold=5,stop=.6,target=1.2,trail=.4)),
       'NATR':dict(minimum=.35),'score70':dict(score=70)}

def experiment(symbols,prefix):
    Path("reports/control").mkdir(exist_ok=True,parents=True)
    hours=aggregate(load(SYMBOLS[0]),60)
    btc=[btc_trend(hours[max(0,i-200):i]) for i in range(len(hours))]
    events=[]
    for s in symbols:
        found=list(candidates(s,load(s),btc))
        print(s,len(found),flush=True)
        events.extend(found)
    events.sort()
    for period,first,last in [('train',1,4),('test',4,7)]:
        base=run(events,month(first),month(last))
        if base:
            print(period,'MFE median/max',median(r['mfe5_pct'] for r in base),max(r['mfe5_pct'] for r in base),
                  'legs',Counter(r['legs'] for r in base),'NATR median',median(r['natr'] for r in base))
    print('trades wins tp1 gross fees slip net drawdown')
    train={}
    for name,kwargs in cases.items():
        rows=run(events,month(1),month(4),**kwargs)
        print('train',name,stats(rows))
        if len(rows)>=30:
            train[name]=stats(rows)[6]
    winner=max(train,key=train.get) if train else 'A'
    print('best training net (min 30 trades)',winner)
    for name in dict.fromkeys(['A',winner]):
        rows=run(events,month(4),month(7),**cases[name])
        print('test',name,stats(rows),Counter(r['reason'] for r in rows))
        for s in symbols:
            print(s,stats([r for r in rows if r['symbol']==s]))
        for m in range(4,7):
            print(m,stats([r for r in rows if month(m)<=r['start']<month(m+1)]))
        if rows:
            with open('reports/control/trades-'+prefix+name+'.csv','w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
                w.writeheader()
                w.writerows(rows)

if __name__=='__main__':
    experiment(SYMBOLS[1:],'core-')
    experiment(EXTRA,'extra-')
