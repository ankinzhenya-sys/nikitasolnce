"""Local compact cache of closed candles, prior liquidity, trend and NATR."""
from array import array
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime,timezone
from study import aggregate, read_months
from universe import ROOT,ALL,MONTHS
from experiments import BLIND
from strategy import trend, natr
import calendar

PERIODS={'main':MONTHS,'past':BLIND}
CACHE=ROOT/'fast'
def bounds(period):
    first=PERIODS[period][1]
    y,m=map(int,PERIODS[period][-1].split('-'))
    return (calendar.timegm((*map(int,first.split('-')),1,0,0,0))*1000,
            calendar.timegm((y,m+1,1,0,0,0))*1000)

def build(task):
    period,s=task
    start,end=bounds(period)
    b=read_months(s,PERIODS[period])
    h,f=aggregate(b,60),aggregate(b,5)
    begin=(start-b[0].time)//60000
    total=sum(x.volume for x in b[begin-1440:begin])
    data=array('d')
    for i in range(begin-60,begin):
        x=b[i]
        data.extend((x.opening,x.high,x.low,x.close,0,0,0))
    counts=[0]*5
    for i in range(begin,len(b)):
        x=b[i]
        if i%60==0:
            d=trend(h[i//60-100:i//60])
        if i%5==0:
            score=natr(f[i//5-100:i//5])
        data.extend((x.opening,x.high,x.low,x.close,total,d,score))
        if total>50e6:
            counts[0]+=1
            if score>=.5:
                counts[1]+=1
                if d:
                    counts[2]+=1
            if d and score>=.35:
                counts[3]+=1
            if d:
                counts[4]+=1
        total+=x.volume-b[i-1440].volume
    assert len(data)==7*((end-start)//60000+60)
    with (CACHE/f'{period}-{s}.bin').open('wb') as stream:
        data.tofile(stream)
    print(period,s,*counts,flush=True)

if __name__=='__main__':
    CACHE.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(build,[(period,s) for period in PERIODS for s in ALL]))
