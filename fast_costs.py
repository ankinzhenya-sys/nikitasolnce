"""Recheck selected scenarios including funding on remaining size."""
from fast_test import *
from funding import key, load_rates, ThreadPoolExecutor

def prepare(needed,files,start):
    # Some monthly mark archives omit whole dates. Use the contract open
    # consistently in this comparison. Rate sign and remaining qty are exact.
    pairs=sorted({(s,key(t)) for s,t in needed})
    with ThreadPoolExecutor(10) as pool:
        rates=dict(zip(pairs,pool.map(load_rates,pairs)))
    result={}
    for s,t in needed:
        rate=rates[s,key(t)].get(t)
        if rate is not None:
            result[s,t]=(rate,files[s][7*(60+(t-start)//MIN)])
    return result

CASES=[('press',Rules(),None),('press',Rules(stop=.3,target=.6,trail=.2),None),
       ('pair',Rules(stop=.3,target=.6,trail=.2),30),
       ('combined',Rules(stop=.3,target=.6,trail=.2),30)]

def check(period):
    src=read(period)
    table={}
    checked=set()
    for attempt in range(6):
        trials=[run(period,src,mode,r,cap,table) for mode,r,cap in CASES]
        needed={(row['symbol'],t) for _,rows,_ in trials for row in rows for t,_ in row['payments']}-checked
        if not needed:
            break
        table.update(prepare(needed,src[0],bounds(period)[0]))
        checked.update(needed)
    else:
        raise ValueError('Funding coverage changed between iterations')
    stats=[]
    daily=[]
    for a,rows,days in trials:
        stats.append(a)
        for day,n in days.items():
            daily.append(dict(mode=a['mode'],stop=a['sl'],cap=a['cap'],
                              day_msk=datetime.fromtimestamp(day*86400,timezone.utc).date(),entries=n))
        if a['mode']=='press' and a['sl']==.3:
            save(period+'-press.csv',[{k:v for k,v in row.items() if k!='payments'} for row in rows])
    save(period+'-daily.csv',daily)
    save(period+'-funded.csv',stats)
    print(stats,flush=True)

if __name__=='__main__':
    for p in ('main','past'):
        check(p)
