"""Minute setups from closed bars only. The caller supplies the 1h direction."""
from strategy import Signal

MODES=('pair','box','pullback','combined','squeeze','steps','press')

def local_setup(b,d,mode,offset=2):
    if not d or len(b)<20:
        return
    b=b[-20:]
    direction=lambda x: x.high if d==1 else -x.low
    edges=list(map(direction,b))
    c=d*b[-1].close
    a=sum(x.high-x.low for x in b)/20
    if a<=0:
        return
    options=[]
    if mode in ('pair','combined','squeeze','steps','press'):
        level=max(edges)
        hits=[j for j,v in enumerate(edges) if level-v<=a*.25]
        if (hits[-1]-hits[0]>=3 and
            min(d*x.close for x in b[hits[0]:hits[-1]])<=level-.75*a and
            c>d*b[-3].close):
            filters=pair_filters(b,d)
            if mode in ('pair','combined') or mode in filters:
                options.append((mode if mode!='combined' else 'pair',level,2))
    if mode in ('box','combined'):
        if (c>d*b[-3].close and sum(x.high-x.low for x in b[-5:])<=4*a):
            options.append(('box',max(edges[-5:]),1))
    if mode in ('pullback','combined'):
        # An impulse over 10 bars, then a countertrend bar and a turn.
        if (d*(b[-3].close-b[-13].close)>=a and
            d*(b[-3].close-b[-2].close)>=.25*a and c>d*b[-2].close):
            options.append(('pullback',max(edges[-2:]),1))
    for label,z,hits in options:
        level=d*z
        prices=tuple(level*(1+d*k/10000) for k in (-offset,0,offset))
        if 0<d*prices[0]-c<=.8*a:
            return Signal(level,prices,{label:1},hits,
                          1-sum(x.high-x.low for x in b[-5:])/(5*a))

def pair_filters(b,d):
    result=[]
    last=sum(x.high-x.low for x in b[-5:])*4
    total=sum(x.high-x.low for x in b[-20:])
    if last<=.85*total:
        result.append('press')
    if last<=.8*total:
        result.append('squeeze')
    lows=[x.low if d==1 else -x.high for x in b[-5:]]
    if sum(y>x for x,y in zip(lows,lows[1:]))>=3:
        result.append('steps')
    return result
