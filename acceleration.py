"""Exploratory screen on a previously examined sample."""
from study import ROOT, OUT, SYMS, portfolio, read_months, month
from strategy import natr
from bot import aggregate
import json,csv

def main():
    grid=[]
    for s in SYMS:
        b=read_months(s)
        f=aggregate(b,5)
        for r in json.loads((ROOT/(s+'.json')).read_text()):
            if r['kind']!='grid' or r['hold']:
                continue
            j=(r['start']-b[0].time)//300000-12
            prev=natr(f[j-100:j])
            grid.append((r,r['natr']/prev))
    with open(OUT/'acceleration.csv','w',newline='') as stream:
        w=csv.writer(stream,lineterminator='\n')
        w.writerow(['from_month','min_ratio','positions','tp1','gross','net'])
        for lo,hi in [(1,7),(7,12)]:
            for ratio in [1,1.5,2]:
                rows=portfolio([r for r,a in grid if month(lo)<=r['start']<month(hi) and a>=ratio])
                w.writerow([lo,ratio,len(rows),sum(r['tp1'] for r in rows),
                            round(sum(r['gross'] for r in rows),6),
                            round(sum(r['net'] for r in rows),6)])

if __name__=='__main__':
    main()
