"""Audit the chosen grid on public aggregate prints, without private API access."""
from datetime import datetime, timezone
from experiments import OUT, ROOT, SYMS, download, save, json, csv, Position, Rules
import zipfile

def tape_path(symbol,t):
    date=datetime.fromtimestamp(t/1000,timezone.utc).date()
    return f'{symbol}-aggTrades-{date}.zip'

def prints(name,start):
    with zipfile.ZipFile(ROOT/name) as z:
        with z.open(z.namelist()[0]) as stream:
            for line in stream:
                if not line[:1].isdigit():
                    continue
                r=line.split(b',')
                t=int(r[5])
                if t>=start:
                    yield t,float(r[1])

def execute(event,ticks,fee=5,slip=1):
    rules=Rules(entry=fee,take=fee,exit=fee,slip=slip,stop=1,target=2,trail=.5)
    d=event['d']
    entries=event['entries']
    fills=[]
    p=None
    last=event['start']
    for t,price in ticks:
        if t<last:
            raise ValueError('Out of order tape')
        last=t
        if t<event['start']+60000 and not (p and p.half):
            while len(fills)<3 and d*(price-entries[len(fills)])>=0:
                fills.append(price)
                p=Position(d,fills,rules)
        if p is None:
            if t>=event['start']+60000:
                return dict(status='miss',end=t,legs=0,tp1=False,net=0)
            continue
        if d*(price-p.stop)<=0:
            p.sell(price,p.qty,rules.exit)
            return dict(status='trail' if p.half else 'stop',end=t,legs=len(fills),
                        tp1=p.half,net=p.pnl)
        if not p.half and d*(price-p.target)>=0:
            p.sell(p.target,p.qty/2,rules.take)
            p.half=True
        if p.half:
            p.stop=d*max(d*p.stop,d*p.be,d*price*(1-d*rules.trail/100))
    if not p:
        raise ValueError('Incomplete tape')
    return dict(status='open',end=last,legs=len(fills),tp1=p.half,net=p.mark(price))

def windows(s,start,end):
    for day in range(start//86400000,end//86400000+1):
        name=tape_path(s,day*86400000)
        download(name)
        yield from prints(name,start)

def audit():
    events={(e['symbol'],e['start']):e for s in SYMS
            for e in json.loads((ROOT/f'abc-True-{s}.json').read_text())
            if e['width']==360 and e['flags']['three']}
    rows=[]
    with open(OUT/'check-three-6.csv') as f:
        for r in csv.DictReader(f):
            s,t=r['symbol'],int(r['start'])
            event=events[s,t]
            result=execute(event,windows(s,t,int(r['end'])))
            rows.append(dict(symbol=s,start=t,bar_exit=int(r['end']),bar_net=float(r['net']),**result))
    print(len(rows),sum(r['net'] for r in rows),sum(r['tp1'] for r in rows))
    if len(rows)==32:
        save('tape.csv',rows)
    return rows

if __name__=='__main__':
    audit()
