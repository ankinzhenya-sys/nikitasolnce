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

    def __post_init__(self):
        if not (all(0<=x<1000 for x in (self.entry,self.take,self.exit,self.slip))
                and all(0<x<100 for x in (self.trail,self.stop,self.target))
                and 0<self.leg<=5/3 and self.hold>=0):
            raise ValueError('Invalid fees, size or distances')

    def breakeven(self,p,d):
        return p*(1+d*(self.entry+self.slip)/10000)/(1-d*(self.exit+self.slip)/10000)

class Position:
    def __init__(self,d,fills,r):
        self.d,self.fills,self.r=d,fills,r
        self.qty=sum(r.leg/p for p in fills)
        self.nominal=r.leg*len(fills)
        self.avg=self.nominal/self.qty
        self.stop=self.avg*(1-d*r.stop/100)
        self.target=self.avg*(1+d*r.target/100)
        self.be=r.breakeven(self.avg,d)
        self.age=0
        self.half=False
        self.fees=self.nominal*r.entry/10000
        self.slippage=self.nominal*r.slip/10000
        self.gross=0
        self.reason=None

    @classmethod
    def open(cls,x,d,entries,r):
        best=x.high if d==1 else x.low
        fills=[p for p in entries if d*(best-p)>=0]
        return cls(d,fills,r) if fills else None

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

    def step(self,x):
        self.age+=1
        d=self.d
        best,worst=(x.high,x.low) if d==1 else (x.low,x.high)
        price=x.close
        # The previous stop takes precedence if intrabar ordering is unknown.
        if d*(worst-self.stop)<=0:
            self.reason='trail' if self.half else 'stop'
            price=self.stop
        elif self.age>1:
            if not self.half and d*(best-self.target)>=0:
                self.sell(self.target,self.qty/2,self.r.take)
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
        if self.reason:
            self.sell(price,self.qty,self.r.exit)
        return self.reason
