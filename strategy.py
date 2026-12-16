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

class Signal(NamedTuple):
    level: float
    entries: tuple
    points: dict
    touches: int
    compression: float

    @property
    def score(self):
        return sum(self.points.values())

def btc_trend(hours):
    if len(hours)<200:
        return 0
    spread=ema(hours,50)-ema(hours,200)
    return (spread>0)-(spread<0)

def signal(b,d,offset=2,sloped=False,hours=(),btc=0):
    if not d or len(b)<60:
        return
    n=len(b)
    edge=[x.high if d==1 else -x.low for x in b]
    c=[d*x.close for x in b]
    a=atr(b[:-5])
    if a<=0 or atr(b[-6:])>.7*a or c[-1]<=c[-5]:
        return
    compression=1-atr(b[-6:])/a
    piv=[i for i in range(2,n-5) if edge[i]==max(edge[i-2:i+3])]
    if not sloped:
        # Either pivot can be the higher normalized edge. Its companion
        # must lie within 0.25 ATR. Keep all pivots for touch counting.
        factor=1-d*offset/10000
        lo=c[-1]/factor-.25*a
        hi=(c[-1]+.6*a)/factor
        candidates=[k for k in piv if lo-1e-10*abs(lo)<=edge[k]<=hi+1e-10*abs(hi)]
    else:
        candidates=piv
    for j in reversed(candidates):
        for i in reversed(candidates):
            if j-i<6:
                continue
            slope=(edge[j]-edge[i])/(j-i) if sloped else 0
            if abs(slope)>.04*a or (not sloped and abs(edge[i]-edge[j])>.25*a):
                continue
            base=edge[i] if sloped else max(edge[i],edge[j])
            level=base+slope*(n-1-i)
            entry=level-abs(level)*offset/10000
            if not (0<entry-c[-1]<=.6*a and max(edge[-5:])<entry):
                continue
            if min(c[i:j])>min(edge[i],edge[j])-a:
                continue
            if any(edge[k]>base+slope*(k-i)+.25*a for k in range(i,n)):
                continue
            hits=[i,j]
            for k in piv:
                if (abs(edge[k]-base-slope*(k-i))<=.25*a
                    and all(abs(k-r)>=6 for r in hits)):
                    hits.append(k)
            lows=[x.low if d==1 else -x.high for x in b[-5:]]
            rising=sum(y>x for x,y in zip(lows,lows[1:]))
            quiet=mean(x.volume for x in b[-5:])<mean(x.volume for x in b[-25:-5])
            strong=hours and abs(ema(hours,20)-ema(hours,50))>=atr(hours)
            points=dict(trend=15,strength=10 if strong else 0,
                        level=15 if j-i>=15 else 10,touches=10 if len(hits)>=3 else 5,
                        pressure=15 if rising>=3 else 10,compression=10 if compression>=.5 else 5,
                        volume=10 if quiet else 0,
                        btc=5 if btc==d else 0)
            prices=tuple(d*level*(1+d*k/10000) for k in (-offset,0,offset))
            return Signal(d*level,prices,points,len(hits),compression)

def setup(b,d,offset=2,sloped=False):
    s=signal(b[-180:],d,offset,sloped)
    return s.entries[0] if s else None

def quality(b,d,level):
    a=atr(b[-180:-5])
    edge=[x.high if d==1 else -x.low for x in b]
    c=[d*x.close for x in b]
    z=d*level
    piv=[j for j in range(2,len(b)-2) if edge[j]==max(edge[j-2:j+3])]
    last_break=max((j for j,v in enumerate(edge) if v>z+.25*a),default=-1)
    hits=[]
    for j in piv:
        if j<=last_break or j>=len(b)-5 or abs(edge[j]-z)>.25*a:
            continue
        if not hits or (j-hits[-1]>=6 and min(c[hits[-1]:j])<=z-a):
            hits.append(j)
    depths=[(z-min(c[u:v]))/a for u,v in zip(hits,hits[1:])]
    obstacle=any(z+.25*a<edge[j]<z+.015*level for j in piv)
    return dict(three=len(hits)>=3,four=len(hits)>=4,five=len(hits)>=5,age=bool(hits and 30<=len(b)-hits[0]<=360),
                bounce=bool(depths and min(depths)>=1.5),clear=not obstacle,
                shrink=len(depths)>=2 and depths[-2]>depths[-1]>((z-min(c[hits[-1]:]))/a))

def swing_stop(b,d,entry,buffer=.1):
    """Last unbroken five-bar pivot in 60 closed minutes, plus ATR buffer."""
    if len(b)<60:
        return None
    bars=b[-60:]
    lows=[x.low if d==1 else -x.high for x in bars]
    pad=buffer*atr(bars)
    for i in range(len(bars)-3,1,-1):
        v=lows[i]
        if (v<min(lows[i-2:i]) and v<=min(lows[i+1:]) and
            v<d*entry and v-pad<d*bars[-1].close):
            return d*(v-pad)
    return None
