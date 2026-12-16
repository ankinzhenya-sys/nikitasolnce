"""Reprice the two 2R/3R/4R grids at public prints on the 2025 autumn sample."""
from audit import windows
from grid_study import ROOT, OUT, SYMS, modes, json, csv, write, Position, swing_stop, Bar

def execute(event,ticks,r):
    d=event['d']
    entries=event['entries']
    anchor=swing_stop([Bar(*x) for x in event['prev']],d,entries[0]) if r.swing else None
    fills=[]
    p=None
    last=event['start']
    for t,price in ticks:
        if t<last:
            raise ValueError('Unsorted trades')
        last=t
        if t<event['start']+60000 and not (p and p.hits):
            while len(fills)<3 and d*(price-entries[len(fills)])>=0:
                fills.append(price)
                p=Position(d,fills,r,anchor)
        if p is None:
            if t>=event['start']+60000:
                return ('miss',t,0,0.)
            continue
        if d*(price-p.stop)<=0:
            p.sell(price,p.qty,r.exit)
            return ('stop',t,p.hits,p.pnl)
        p.fill_grid(price)
        if p.hits==3:
            return ('grid',t,3,p.pnl)
    if not p:
        raise ValueError('No prints')
    return ('open',last,p.hits,p.mark(price))

def main():
    events={(e['symbol'],e['start']):e for s in SYMS for e in
            json.loads((ROOT/f'paths-autumn-{s}.json').read_text())}
    rules=dict(modes())
    output=[]
    with open(OUT/'trades.csv') as f:
        for row in csv.DictReader(f):
            mode=row['mode']
            if row['period']!='autumn' or mode not in ('fixed-234','swing-234'):
                continue
            t,s=int(row['start']),row['symbol']
            status,end,hits,net=execute(events[s,t],windows(s,t,int(row['end'])),rules[mode])
            output.append(dict(mode=mode,symbol=s,start=t,bar_net=row['net'],status=status,
                               end=end,hits=hits,net=net))
    write('tape.csv',output)
    for m in ['fixed-234','swing-234']:
        rows=[r for r in output if r['mode']==m]
        print(m,len(rows),sum(r['status']=='open' for r in rows),sum(r['net'] for r in rows))

if __name__=='__main__':
    main()
