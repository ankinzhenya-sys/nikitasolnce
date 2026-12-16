from statistics import mean
from typing import NamedTuple

class Bar(NamedTuple):
    time: int  # open time, UTC ms
    high: float
    low: float
    close: float
    volume: float  # quote currency

def atr(b):
    tr = [max(y.high, x.close)-min(y.low, x.close) for x,y in zip(b,b[1:])]
    a = mean(tr[:14])
    for v in tr[14:]:
        a = (13*a+v)/14
    return a

def natr(b):
    return 100*atr(b)/b[-1].close

def ema(b,n):
    v = b[0].close
    for x in b[1:]:
        v += 2*(x.close-v)/(n+1)
    return v

def trend(h):
    if len(h)<100:
        return 0
    fast,slow = ema(h,20),ema(h,50)
    for d in (1,-1):
        if all(d*x>0 for x in (h[-1].close-fast,fast-slow,fast-ema(h[:-3],20))):
            return d
    return 0

def setup(b,d,offset=2,sloped=False):
    if not d or len(b)<60:
        return
    b=b[-60:]
    edge=[x.high if d==1 else -x.low for x in b]
    c=[d*x.close for x in b]
    a=atr(b[:-5])
    if a<=0 or atr(b[-6:])>.7*a or c[-1]<=c[-5]:
        return
    piv=[i for i in range(2,55) if edge[i]==max(edge[i-2:i+3])]
    for j in reversed(piv):
        for i in reversed(piv):
            if j-i<6 or min(c[i:j])>min(edge[i],edge[j])-a:
                continue
            slope=(edge[j]-edge[i])/(j-i) if sloped else 0
            if abs(slope)>.04*a or (not sloped and abs(edge[i]-edge[j])>.25*a):
                continue
            base=edge[i] if sloped else max(edge[i],edge[j])
            level=base+slope*(59-i)
            if any(edge[k]>base+slope*(k-i)+.25*a for k in range(i,60)):
                continue
            entry=level-abs(level)*offset/10000
            if 0<entry-c[-1]<=.6*a and max(edge[-5:])<entry:
                return d*entry
