"""One-factor-at-a-time sensitivity checks on the same entry candidates."""
import json
from dataclasses import replace
from grid_study import ROOT, SYMS, portfolio, simulate, summarize, write
from strategy import Bar, quality, atr
from execution import Rules

def variants(e):
    bars=[Bar(*b) for b in e['prev']]
    features=quality(bars,e['d'],e['entries'][1])
    grid=Rules(stop=1,grid=(2,3,4))
    trail=Rules(stop=1,target=2,trail=.5)
    yield 'grid', grid
    yield ('long' if e['d']==1 else 'short'),grid
    for name in ('four','five'):
        if features[name]:
            yield name,grid
    for w in ((.2,.3,.5),(.3,.3,.4),(.5,.3,.2)):
        yield 'weights-'+''.join(str(round(x*10)) for x in w),replace(grid,weights=w)
    for frac in (.3,.5,.7):
        yield f'trail-{int(frac*100)}',replace(trail,take_fraction=frac)
    pct=100*atr(bars[-60:])/bars[-1].close
    yield 'trail-atr',replace(trail,trail=pct)

def evaluate():
    output=[]
    for label in ('main','autumn','spring'):
        groups={}
        for s in SYMS:
            for e in json.loads((ROOT/f'paths-{label}-{s}.json').read_text()):
                for key,rules in variants(e):
                    groups.setdefault(key,[]).append(simulate(e,rules))
        for key in sorted(groups.keys()|{'four','five'}):
            rows=portfolio(groups.get(key,[]))
            output.append(dict(period=label,variant=key,**summarize(rows)))
            print(label,key,len(rows),output[-1]['net'])
    write('variants.csv',output)

if __name__=='__main__':
    evaluate()
