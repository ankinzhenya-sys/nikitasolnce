"""Audit the first Q2 baseline trade using Binance transaction order."""
from history import ROOT,download
import csv,io,zipfile
from datetime import datetime,timezone

def audit(r):
    start=int(r['start'])
    day=datetime.fromtimestamp(start/1000,timezone.utc).date()
    s=r['symbol']
    name=f'{s}-aggTrades-{day}.zip'
    download(name)
    d=int(r['side'])
    if 'level' in r:
        level=float(r['level'])
    else:
        from study import read_months, MINUTE
        from strategy import signal
        b=read_months(s)
        i=(start-b[0].time)//MINUTE
        level=signal(b[i-180:i],d).level
    entries=[level*(1+d*k/10000) for k in (-2,0,2)]
    size=0
    total=0
    partial=False
    stop=None
    with zipfile.ZipFile(ROOT/name) as z:
        with z.open(z.namelist()[0]) as data:
            for row in csv.reader(io.TextIOWrapper(data)):
                if not row[0].isdigit():
                    continue
                t=int(row[5])
                if t<start:
                    continue
                p=float(row[1])
                while t<start+60000 and entries and d*(p-entries[0])>=0 and not partial:
                    hit=entries.pop(0)
                    size+=5/3/hit
                    total+=5/3
                    avg=total/size
                    stop=avg*(1-d*.005)
                    print('entry',t,hit,'trade',p)
                if not size:
                    if t>=start+60000:
                        raise ValueError('No entry, verify archives')
                    continue
                if d*(p-stop)<=0:
                    print('trail' if partial else 'stop',t,stop,'trade',p)
                    return
                if not partial and d*(p/avg-1)>=.01:
                    partial=True
                    print('tp1',t,p)
                if partial:
                    stop=d*max(d*stop,d*p*(1-d*.003))
    print('open at end of day')

if __name__=='__main__':
    with open('reports/alts-Q2-base.csv') as stream:
        audit(next(csv.DictReader(stream)))
    with open('reports/hold/test-0.csv') as stream:
        for r in list(csv.DictReader(stream))[:2]:
            audit(r)
