"""Compare price-only exits with identical pre-trade signals."""
import csv
import json
from pathlib import Path
from statistics import median, mean
from experiments import SYMS, ROOT, portfolio, COSTS, summary
from execution import Rules, Position
from strategy import Bar, swing_stop

OUT=Path('reports/grid')

def modes():
    for anchor in ('fixed','swing'):
        yield anchor+'-trail', Rules(stop=1,target=2,trail=.5,swing=anchor=='swing')
        for levels in [(2,3,4),(1,3,5)]:
            for lock in (False,True):
                name=anchor+'-'+''.join(map(str,levels))+('-be' if lock else '')
                yield name,Rules(stop=1,grid=levels,lock=lock,swing=anchor=='swing')

def simulate(e,r):
    d=e['d']
    entries=e['entries']
    anchor=swing_stop([Bar(*x) for x in e['prev']],d,entries[0]) if r.swing else None
    p=Position.open(Bar(*e['bars'][0]),d,entries,r,anchor)
    if not p:
        return None
    stop=p.stop
    for row in e['bars']:
        x=Bar(*row)
        if p.step(x):
            break
    if not p.reason and not e['at_end']:
        raise ValueError('Insufficient path for stop')
    net=p.pnl if p.reason else p.mark(x.close)
    return dict(symbol=e['symbol'],start=e['start'],end=x.time,side=d,legs=len(p.fills),
                avg=p.avg,stop=stop,stop_pct=abs(1-stop/p.avg)*100,risk=p.risk,
                targets=p.targets or (p.target,),tp1=p.half,hits=p.hits or int(p.half),
                minutes=p.age,reason=p.reason or 'open',fees=p.fees,slippage=p.slippage,
                gross=net+p.fees+p.slippage,net=net,net_R=net/p.risk)

def summarize(rows):
    wins=[r['net'] for r in rows if r['reason']!='open' and r['net']>1e-10]
    losses=[-r['net'] for r in rows if r['reason']!='open' and r['net']< -1e-10]
    result=summary(rows)
    result['wins']=len(wins)
    result.update(losses=len(losses),flat=len(rows)-result['open']-len(wins)-len(losses),
                  complete=sum(r['hits']==3 for r in rows),
                  realized_ratio=round(mean(wins)/mean(losses),4) if wins and losses else None,
                  avg_R=round(mean(r['net_R'] for r in rows),4) if rows else None,
                  median_stop=round(median(r['stop_pct'] for r in rows),4) if rows else None,
                  minutes=median(r['minutes'] for r in rows) if rows else None)
    return result

def write(file,rows):
    with open(OUT/file,'w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)

def evaluate(labels):
    from dataclasses import replace
    OUT.mkdir(exist_ok=True,parents=True)
    stats=[]
    ledger=[]
    for label in labels:
        events=[e for s in SYMS for e in json.loads((ROOT/f'paths-{label}-{s}.json').read_text())]
        for name,r in modes():
            for fees in ('base','discount','stress'):
                entry,take,exit_fee,slip=COSTS[fees]
                rules=replace(r,entry=entry,take=take,exit=exit_fee,slip=slip)
                raw=[x for e in events if (x:=simulate(e,rules)) is not None]
                rows=portfolio(raw)
                record=dict(period=label,mode=name,cost=fees,no_stop=len(events)-len(raw),
                            blocked=len(raw)-len(rows),**summarize(rows))
                stats.append(record)
                if fees=='base':
                    ledger.extend(dict(period=label,mode=name,**x) for x in rows)
                    print(*(record[k] for k in ('period','mode','n','open','complete','net','realized_ratio','minutes','median_stop')))
    write('results.csv',stats)
    write('trades.csv',ledger)

if __name__=='__main__':
    evaluate(['main','autumn','spring'])
