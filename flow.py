"""Public L2 snapshots and intervening aggregate trades. Absorption is a proxy."""
from collections import defaultdict

def measure(before,after,trades,d,seconds):
    if seconds<=0:
        raise ValueError('Nonpositive sampling window')
    def book(snapshot,side):
        return {float(p):float(q) for p,q in snapshot[side]}
    bids,asks=book(after,'bids'),book(after,'asks')
    side='asks' if d==1 else 'bids'
    old,new=book(before,side),book(after,side)
    traded=defaultdict(float)
    cvd=buy=sell=0.
    path=[]
    count=0
    for t in trades:
        p,q=float(t['p']),float(t['q'])
        sign=-1 if t['m'] else 1
        if sign==d:
            traded[p]+=q
        if sign==1:
            buy+=p*q
        else:
            sell+=p*q
        cvd+=sign*q
        path.append(cvd)
        count+=int(t['l'])-int(t['f'])+1
    replenished=sum(p*min(q,max(0,new.get(p,0)-old[p]+q))
                    for p,q in traded.items() if p in old and p in new)
    bid=sum(p*q for p,q in bids.items())
    ask=sum(p*q for p,q in asks.items())
    imbalance=(bid-ask)/(bid+ask)
    delta=buy-sell
    return dict(bid_usdt=bid,ask_usdt=ask,imbalance=imbalance,delta_usdt=delta,
                cvd_base=cvd,cvd_range=[min(path,default=0),max(path,default=0)],
                trades_per_sec=count/seconds,absorption_usdt=replenished,
                points=5*int(d*imbalance>0)+5*int(d*delta>replenished))
