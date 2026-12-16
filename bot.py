import argparse, csv, json, time
from urllib.request import urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
from strategy import Bar, trend, natr, setup

MINUTE=60000

def check(b,step):
    if any(not (0<x.low<=x.close<=x.high and x.volume>=0) or x.time%step for x in b) or any(y.time-x.time!=step for x,y in zip(b,b[1:])):
        raise ValueError("Invalid candles or gaps")

def aggregate(b,n):
    size=n*MINUTE
    return [Bar(x.time,max(y.high for y in b[i:i+n]),min(y.low for y in b[i:i+n]),
                b[i+n-1].close,sum(y.volume for y in b[i:i+n]))
            for i,x in enumerate(b) if x.time%size==0 and i+n<=len(b)]

def get(path,**params):
    url='https://fapi.binance.com/fapi/v1/'+path+'?'+urlencode(params)
    try:
        with urlopen(url,timeout=10) as r:
            return json.load(r)
    except HTTPError as e:
        raise SystemExit(str(e)+' '+e.read(400).decode(errors='replace'))
    except OSError as e:
        raise SystemExit("Binance unavailable: "+str(e))

def bars(s,tf,n,now):
    step={'1m':1,'5m':5,'1h':60}[tf]*MINUTE
    end=now//step*step-1
    b=[Bar(int(x[0]),*map(float,(x[2],x[3],x[4],x[7]))) for x in
       get('klines',symbol=s,interval=tf,limit=n,endTime=end)]
    check(b,step)
    return b if len(b)==n and b[-1].time+step==end+1 else []

def scan(args):
    info=get('exchangeInfo')
    symbols={x['symbol']:x for x in info['symbols'] if x['status']=='TRADING'
             and x['contractType']=='PERPETUAL' and x['quoteAsset']=='USDT'}
    now=get('time')['serverTime']
    ranked=[]
    for t in get('ticker/24hr'):
        s=t['symbol']
        if s in symbols and float(t['quoteVolume'])>=50e6:
            b=bars(s,'5m',100,now)
            if b and natr(b)>=.35:
                ranked.append((natr(b),s))
    print('Candidates',len(ranked))
    for score,s in sorted(ranked,reverse=True)[:10]:
        d=trend(bars(s,'1h',100,now))
        p=setup(bars(s,'1m',60,now),d,args.offset,args.sloped) if d else None
        print(s,round(score,3),'NATR %', 'trend',d)
        if p:
            q=get('ticker/bookTicker',symbol=s)
            bid,ask=float(q['bidPrice']),float(q['askPrice'])
            filters={f['filterType']:f for f in symbols[s]['filters']}
            if (0<bid<=ask<=bid*1.0003 and (ask<p if d==1 else bid>p)
                and float(filters['MIN_NOTIONAL']['notional'])<=5
                and get('time')['serverTime']//MINUTE==now//MINUTE):
                print('WATCH',s,'LONG' if d==1 else 'SHORT',p,flush=True)

def simulate(b,d,p,cost):
    # One bar to activate. No favorable exit on activation bar.
    if (b[0].high<p if d==1 else b[0].low>p):
        return
    gains=0
    hits=0
    for k,x in enumerate(b[:5]):
        worst=x.low if d==1 else x.high
        best=x.high if d==1 else x.low
        if d*(worst/p-1)<=-.005+1e-12:
            gains-=(3-hits)*.005
            break
        if k:
            while hits<3 and d*(best/p-1)>=.01+.005*hits-1e-12:
                gains+=.01+.005*hits
                hits+=1
        if hits==3:
            break
    else:
        gains+=(3-hits)*d*(x.close/p-1)
    return k+1,5*(gains/3-cost/10000)

def replay(b,args):
    check(b,MINUTE)
    h,f=aggregate(b,60),aggregate(b,5)
    if len(h)<101:
        raise ValueError('Need at least 101 complete UTC hours')
    equity=peak=100
    dd=trades=wins=0
    day=None
    i=6000
    while i+5<=len(b):
        t=b[i].time
        if day!=t//86400000:
            day,start=t//86400000,equity
        if equity<=start-1 or equity<5:
            i+=1
            continue
        if i==6000 or t%(60*MINUTE)==0:
            end=(t-h[0].time)//(60*MINUTE)
            d=trend(h[max(0,end-100):end])
        if i==6000 or t%(5*MINUTE)==0:
            end=(t-f[0].time)//(5*MINUTE)
            active=natr(f[end-100:end])>=.35
        p=setup(b[i-60:i],d,args.offset,args.sloped) if active and d else None
        result=simulate(b[i:i+5],d,p,args.cost) if p and sum(x.volume for x in b[i-1440:i])>=50e6 else None
        if result:
            duration,pnl=result
            equity+=pnl
            peak=max(peak,equity)
            dd=max(dd,peak-equity)
            trades+=1
            wins+=pnl>0
            print(t,d,p,duration,round(pnl,6))
            i+=duration+5
        else:
            i+=1
    print(dict(trades=trades,wins=wins,balance=round(equity,5),max_drawdown_usdt=round(dd,5)))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['scan','watch','replay'])
    parser.add_argument('--csv')
    parser.add_argument('--offset',type=float,default=2)
    parser.add_argument('--cost',type=float,default=12)
    parser.add_argument('--sloped',action='store_true')
    args=parser.parse_args()
    if args.cost<0 or abs(args.offset)>20:
        parser.error('Invalid cost or offset')
    if args.mode=='replay':
        if not args.csv:
            parser.error('--csv required')
        with open(args.csv) as stream:
            replay([Bar(int(r['time']),*map(float,[r[k] for k in ('high','low','close','quote_volume')])) for r in csv.DictReader(stream)],args)
    else:
        while True:
            scan(args)
            if args.mode=='scan':
                break
            time.sleep(61-time.time()%60)
