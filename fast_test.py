"""Chronological portfolio replay for intraday entries. No private API calls."""
import csv,json,heapq,mmap
from pathlib import Path
from statistics import median
from collections import Counter
from datetime import datetime, timezone
from fast_data import CACHE,bounds,ALL
from fast_entry import MODES, pair_filters
from execution import Rules,Position
from strategy import Bar

MIN=60000
DAY=1440*MIN
MSK=180*MIN
OUT=Path('reports/entries')

def local_day(t):
    return (t+MSK)//DAY

def read(period):
    files={}
    counts=Counter()
    signals=[]
    for s in ALL:
        with (CACHE/f'{period}-{s}.bin').open('rb') as f:
            files[s]=memoryview(mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)).cast('d')
        totals,items=json.loads((CACHE/f'{period}-{s}.json').read_text())
        counts.update(totals)
        data=files[s]
        for i,d,n,labels,prices in items:
            if labels[0]=='pair':
                b=[Bar(0,*data[j+1:j+4],0) for j in range((i-20)*7,i*7,7)]
                labels.extend(pair_filters(b,d))
            signals.append((i,-n,s,d,labels,prices))
    return files,sorted(signals),counts

def execute(b,i,d,prices,rules,start):
    o,h,l=b[i*7:i*7+3]
    best=h if d==1 else l
    fills=[d*max(d*o,d*p) for p in prices if d*(best-p)>=0]
    p=Position(d,fills,rules)
    payments=[]
    for k in range(i,len(b)//7):
        t=start+(k-60)*MIN
        if k>i and t%3600000==0:
            payments.append((t,p.qty))
        o,h,l,c=b[7*k:7*k+4]
        if k>i and d*(o-p.stop)<0:
            p.stop=o
        if p.step(Bar(t,h,l,c,0)):
            break
    return dict(end=t,minutes=p.age,side=d,legs=len(fills),avg=p.avg,
                reason=p.reason or 'open',tp1=p.half,gross=p.gross if p.reason else p.mark(c)+p.fees+p.slippage,
                fees=p.fees,slip=p.slippage,pre=p.pnl if p.reason else p.mark(c),payments=payments)

def run(period,source,mode,rules,cap=None,table=None):
    data,signals,counts=source
    start,end=bounds(period)
    first,last=local_day(start)+1,local_day(end)
    days=Counter({day:0 for day in range(first,last)})
    positions=[]
    active=set()
    rows=[]
    equity=peak=100.
    dd=0
    day=-1
    halted=False
    triggered=0
    locked=Counter()
    def settle(t):
        nonlocal equity,peak,dd,halted
        while positions and positions[0][0]<t:
            finish,s,net=heapq.heappop(positions)
            active.remove(s)
            equity+=net
            peak=max(peak,equity)
            dd=max(dd,peak-equity)
            if finish//DAY==day and equity<=opening-1:
                halted=True
    for i,neg_n,s,d,labels,prices in signals:
        if mode not in labels:
            continue
        t=start+(i-60)*MIN
        ld=local_day(t)
        if ld<first or ld>=last:
            continue
        triggered+=1
        if t//DAY!=day:
            settle(t//DAY*DAY)
            day=t//DAY
            opening=equity
            halted=False
        settle(t)
        if s in active:
            locked['busy']+=1
            continue
        if halted or equity<5*(len(active)+1):
            locked['risk']+=1
            continue
        if cap and days[ld]>=cap:
            locked['cap']+=1
            continue
        r=execute(data[s],i,d,prices,rules,start)
        r.update(symbol=s,start=t,natr=-neg_n,pattern=labels[0])
        funding=0
        if table is not None:
            for stamp,qty in r['payments']:
                if (s,stamp) in table:
                    rate,mark=table[s,stamp]
                    funding-=d*qty*rate*mark
        r.update(funding=funding,net=r['pre']+funding)
        rows.append(r)
        days[ld]+=1
        active.add(s)
        heapq.heappush(positions,(r['end'],s,r['net']))
    settle(end)
    values=list(days.values())
    stats=dict(period=period,mode=mode,sl=rules.stop,cap=cap or 0,days=len(days),
               triggered=triggered,busy=locked['busy'],risk=locked['risk'],limited=locked['cap'],
               entries=len(rows),per_day=round(len(rows)/len(days),2),median=median(values),
               zero=values.count(0),under=sum(x<20 for x in values),
               target=sum(20<=x<=30 for x in values),above=sum(x>30 for x in values),
               minutes=median(r['minutes'] for r in rows) if rows else None,
               within5=sum(r['minutes']<=5 for r in rows),tp1=sum(r['tp1'] for r in rows),
               wins=sum(r['net']>0 and r['reason']!='open' for r in rows),
               marked=sum(r['reason']=='open' for r in rows),
               **{k:round(sum(r[k] for r in rows),6) for k in ['gross','fees','slip','funding','net']},
               dd=round(dd,6))
    return stats,rows,days

def save(name,rows):
    OUT.mkdir(exist_ok=True,parents=True)
    with (OUT/name).open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)

def compare(period):
    src=read(period)
    print(src[2])
    report=[]
    for mode in MODES:
        for cap in (None,30):
            result,_,_=run(period,src,mode,Rules(),cap)
            print(result,flush=True)
            report.append(result)
    save(period+'-comparison.csv',report)
    save(period+'-filters.csv',[dict(src[2])])

if __name__=='__main__':
    for p in ('main','past'):
        compare(p)
