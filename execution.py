"""Minute-bar execution model. Fees and slippage are in basis points."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Rules:
    entry: float=5
    take: float=5
    exit: float=5
    slip: float=1
    trail: float=.3
    stop: float=.5
    target: float=1
    leg: float=5/3
    hold: int=0
    grid: tuple=()
    lock: bool=False
    swing: bool=False
    weights: tuple=()
    take_fraction: float=.5

    def __post_init__(self):
        if not (all(0<=x<1000 for x in (self.entry,self.take,self.exit,self.slip))
                and all(0<x<100 for x in (self.trail,self.stop,self.target))
                and 0<self.leg<=5/3 and self.hold>=0):
            raise ValueError('Invalid fees, size or distances')

        if self.weights and (len(self.weights)!=3 or min(self.weights)<=0
                             or abs(sum(self.weights)-1)>1e-10):
            raise ValueError('Entry weights must be three positive fractions totaling one')
        if not 0<self.take_fraction<1:
            raise ValueError('Invalid TP1 fraction')
        if self.grid and (self.grid not in ((2,3,4),(1,3,5)) or self.hold):
            raise ValueError('Grid requires three ordered targets and no timeout')
        if self.lock and not self.grid:
            raise ValueError('One-time break-even requires a grid')

    def breakeven(self,p,d):
        return p*(1+d*(self.entry+self.slip)/10000)/(1-d*(self.exit+self.slip)/10000)

class Position:
    def __init__(self,d,fills,r,anchor=None):
        self.d,self.fills,self.r=d,fills,r
        sizes=([3*r.leg*w for w in r.weights[:len(fills)]] if r.weights else [r.leg]*len(fills))
        self.qty=sum(v/p for v,p in zip(sizes,fills))
        self.nominal=sum(sizes)
        self.avg=self.nominal/self.qty
        self.stop=anchor if r.swing else self.avg*(1-d*r.stop/100)
        if self.stop is None or self.stop<=0 or d*(self.avg-self.stop)<=0:
            raise ValueError('Invalid protective stop')
        self.original_qty=self.qty
        self.hits=0
        self.risk=self.qty*(d*(self.avg-self.stop)+self.avg*(r.entry+r.slip)/10000
                            +self.stop*(r.exit+r.slip)/10000)
        # Net result per unit at price t = d*(t-avg) - avg*entry_cost - t*take_cost.
        self.targets=tuple((self.avg*(1+d*(r.entry+r.slip)/10000)+d*m*self.risk/self.qty)
                           /(1-d*(r.take+r.slip)/10000) for m in r.grid)
        if any(t<=0 for t in self.targets):
            raise ValueError('Unreachable short target')
        self.target=self.targets[0] if self.targets else self.avg*(1+d*r.target/100)
        self.be=r.breakeven(self.avg,d)
        self.age=0
        self.half=False
        self.fees=self.nominal*r.entry/10000
        self.slippage=self.nominal*r.slip/10000
        self.gross=0
        self.reason=None

    @classmethod
    def open(cls,x,d,entries,r,anchor=None):
        best=x.high if d==1 else x.low
        fills=[p for p in entries if d*(best-p)>=0]
        if r.swing and (anchor is None or d*(entries[0]-anchor)<=0):
            return None
        return cls(d,fills,r,anchor) if fills else None

    @property
    def pnl(self):
        return self.gross-self.fees-self.slippage

    def mark(self,price):
        """Unrealized plus realized net, excluding a hypothetical exit fee."""
        return self.pnl+self.d*(price-self.avg)*self.qty

    def sell(self,p,q,fee):
        self.gross+=self.d*(p-self.avg)*q
        self.fees+=p*q*fee/10000
        self.slippage+=p*q*self.r.slip/10000
        self.qty-=q

    def fill_grid(self,best):
        d=self.d
        while self.hits<3 and d*(best-self.targets[self.hits])>=0:
            q=self.original_qty/3 if self.hits<2 else self.qty
            self.sell(self.targets[self.hits],q,self.r.take)
            self.hits+=1
            self.half=True  # compatibility: indicates TP1 reached
            if self.hits==1 and self.r.lock:
                self.stop=self.be

    def step(self,x):
        self.age+=1
        d=self.d
        best,worst=(x.high,x.low) if d==1 else (x.low,x.high)
        price=x.close
        # The previous stop takes precedence if intrabar ordering is unknown.
        if d*(worst-self.stop)<=0:
            self.reason=('breakeven' if self.r.lock and self.half else
                         'trail' if not self.targets and self.half else 'stop')
            price=self.stop
        elif self.age>1 and self.targets:
            self.fill_grid(best)
            if self.hits==3:
                self.reason='grid'
            elif self.hits and self.r.lock and d*(x.close-self.stop)<=0:
                self.reason='breakeven'
                price=self.stop
        elif self.age>1:
            if not self.half and d*(best-self.target)>=0:
                self.sell(self.target,self.qty*self.r.take_fraction,self.r.take)
                self.half=True
            if self.half:
                candidate=best*(1-d*self.r.trail/100)
                self.stop=d*max(d*self.stop,d*self.be,d*candidate)
                # A close beyond the new stop confirms a reversal after
                # the extreme. Assume continuous trading, as for initial SL.
                if d*(x.close-self.stop)<=0:
                    self.reason='trail-close'
                    price=self.stop
        if self.r.hold and self.age>=self.r.hold and not self.reason:
            self.reason='timeout'
        if self.reason and self.qty>0:
            self.sell(price,self.qty,self.r.exit)
        return self.reason
