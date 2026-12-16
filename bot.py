import argparse, csv, json, time
from urllib.request import urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
from strategy import Bar, trend, natr, setup

from execution import Rules, Position
from fast_entry import MODES,local_setup
from strategy import signal, btc_trend, quality, swing_stop
from statistics import mean
from pathlib import Path
from itertools import groupby
from heapq import merge
from types import SimpleNamespace

MINUTE=60000
# Explicit exclusions, not a market-cap ranking.
MAJORS=frozenset(s+'USDT' for s in 'BTC ETH BNB SOL XRP DOGE ADA TRX BCH LTC LINK AVAX TON'.split())
MIN_NATR=.5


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

def entry_signal(b,d,h,btc,args):
    if getattr(args,'local',None):
        return local_setup(b,d,args.local,args.offset)
    if getattr(args,'three',False):
        if len(b)<362:
            return
        sig=signal(b[-360:],d,args.offset,False,h,btc)
        if sig and quality(b[-362:],d,sig.level)['three']:
            return sig
        return
    return signal(b,d,args.offset,args.sloped,h,btc)

def entry_time_allowed(t,args):
    return not getattr(args,'utc_pm',False) or t%86400000>=43200000

def scan(args):
    info=get('exchangeInfo')
    symbols={x['symbol']:x for x in info['symbols'] if x['status']=='TRADING'
             and x['contractType']=='PERPETUAL' and x['quoteAsset']=='USDT'}
    ranked=[]
    now=get('time')['serverTime']
    if not entry_time_allowed(now,args):
        print('Outside 12:00–24:00 UTC')
        return
    clock=time.monotonic()
    def current():
        return now+int(1000*(time.monotonic()-clock))
    for t in get('ticker/24hr'):
        s=t['symbol']
        if s not in MAJORS and s in symbols and float(t['quoteVolume'])>50e6:
            b=bars(s,'5m',100,current())
            if b:
                ranked.append((natr(b),s))
    print('Candidates',len(ranked))
    btc=btc_trend(bars('BTCUSDT','1h',200,current()))
    for score,s in sorted(ranked,reverse=True):
        if score<args.min_natr:
            continue
        now_s=current()
        if not entry_time_allowed(now_s,args):
            break
        h=bars(s,'1h',100,now_s)
        d=trend(h)
        if not d:
            continue
        b=bars(s,'1m',args.lookback,now_s)
        sig=entry_signal(b,d,h,btc,args)
        if not sig:
            continue
        rules=getattr(args,'rules',Rules())
        anchor=swing_stop(b,d,sig.entries[0]) if rules.swing else None
        if rules.swing and anchor is None:
            continue
        preview=Position(d,sig.entries,rules,anchor)
        q=get('ticker/bookTicker',symbol=s)
        bid,ask=float(q['bidPrice']),float(q['askPrice'])
        filters={f['filterType']:f for f in symbols[s]['filters']}
        minimum=float(filters['MIN_NOTIONAL']['notional'])
        if (0<bid<=ask<=bid*1.0003 and (ask<sig.entries[0] if d==1 else bid>sig.entries[0])
            and get('time')['serverTime']//MINUTE==now_s//MINUTE):
            print(json.dumps(dict(symbol=s,direction=d,natr=score,btc=btc,
                score=None if getattr(args,'local',None) else sig.score,
                signal=sig._asdict(),minimum=minimum,
                full_fill_plan=dict(stop=preview.stop,risk=preview.risk,
                                    targets=preview.targets or [preview.target]),
                status='LOW_SCORE' if sig.score<args.score else
                'GRID_TOO_SMALL' if minimum>5/3 else 'WATCH')),flush=True)

def read(path):
    with open(path) as stream:
        b=[Bar(int(r['time']),*map(float,[r[k] for k in ('high','low','close','quote_volume')]))
           for r in csv.DictReader(stream)]
    check(b,MINUTE)
    return b

def events(s,b):
    return ((x.time,s,i) for i,x in enumerate(b))

def replay(data,args,r,btc_data=None):
    state={}
    data={s:b for s,b in data.items() if s.upper() not in MAJORS}
    if not data:
        raise ValueError('No eligible altcoin symbols')
    for s,b in data.items():
        h,f=aggregate(b,60),aggregate(b,5)
        if len(h)<101:
            raise ValueError('Need at least 101 complete UTC hours')
        state[s]=SimpleNamespace(h=h,f=f,volume=0,pos=None,hour=None,five=None)
    btc_hours=aggregate(btc_data,60) if btc_data else []
    btc_cache={}
    balance=peak=100.
    dd=reserved=0.
    day=local_date=None
    daily_entries=0
    halted=False
    trades=wins=0
    stream=merge(*(events(s,b) for s,b in data.items()))
    for t,group in groupby(stream,key=lambda item:item[0]):
        if day!=t//86400000:
            day,start=t//86400000,balance
            halted=False
        msk=(t+180*MINUTE)//86400000
        if local_date!=msk:
            local_date,daily_entries=msk,0
        available=balance-reserved
        halted=halted or balance<=start-1
        for _,s,i in group:
            b=data[s]
            x=b[i]
            st=state[s]
            st.volume+=b[i-1].volume if i else 0
            if i>1440:
                st.volume-=b[i-1441].volume
            if i<6000:
                continue
            if not st.pos:
                if getattr(args,'daily_cap',0) and daily_entries>=args.daily_cap:
                    continue
                if (not entry_time_allowed(t,args) or st.volume<=50e6 or halted or
                    available<5 or i<args.lookback):
                    continue
                end=(t-st.h[0].time)//(60*MINUTE)
                if st.hour!=end:
                    st.hour=end
                    st.hours=st.h[max(0,end-100):end]
                    st.d=trend(st.hours)
                end=(t-st.f[0].time)//(5*MINUTE)
                if st.five!=end:
                    st.five=end
                    st.active=natr(st.f[end-100:end])>=args.min_natr
                if not st.active or not st.d:
                    continue
                hour=t//3600000
                if hour not in btc_cache:
                    k=hour-btc_hours[0].time//3600000 if btc_hours else 0
                    btc_cache[hour]=btc_trend(btc_hours[k-200:k]) if 200<=k<=len(btc_hours) else 0
                sig=entry_signal(b[i-args.lookback:i],st.d,st.hours,btc_cache[hour],args)
                if not sig or sig.score<args.score:
                    continue
                anchor=swing_stop(b[i-60:i],st.d,sig.entries[0]) if r.swing else None
                st.pos=Position.open(x,st.d,sig.entries,r,anchor)
                if not st.pos:
                    continue
                daily_entries+=1
                available-=5
                reserved+=st.pos.nominal
                st.record=dict(symbol=s,time=t,side=st.d,score=sig.score,points=sig.points,
                               level=sig.level,entries=st.pos.fills,avg=st.pos.avg,
                               target=st.pos.target,targets=st.pos.targets,risk=st.pos.risk,initial_stop=st.pos.stop)
                st.vol=mean(y.volume for y in b[i-20:i])
                st.record['breakout_volume']=None
            p=st.pos
            if (st.record['breakout_volume'] is None and st.vol and
                p.d*((x.high if p.d>0 else x.low)-st.record['level'])>=0):
                st.record['breakout_volume']=x.volume/st.vol
            if p.step(x):
                reserved-=p.nominal
                balance+=p.pnl
                peak=max(peak,balance)
                dd=max(dd,peak-balance)
                trades+=1
                wins+=p.pnl>0
                print(json.dumps(dict(**st.record,end=t,reason=p.reason,tp1=p.half,grid_hits=p.hits,
                    last_stop=p.stop,fees=p.fees,slippage=p.slippage,pnl=p.pnl)))
                st.pos=None
    marks=[]
    for symbol,st in state.items():
        if st.pos:
            last=data[symbol][-1]
            marks.append(dict(**st.record,reason="open",as_of=last.time,
                              tp1=st.pos.half,stop=st.pos.stop,
                              marked_pnl=st.pos.mark(last.close)))
    result=dict(open_positions=marks,equity=round(balance+sum(m["marked_pnl"] for m in marks),6),trades=trades,wins=wins,balance=round(balance,6),max_drawdown_usdt=round(dd,6))
    print(json.dumps(result))
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['scan','watch','replay'])
    parser.add_argument('--csv',nargs='+')
    parser.add_argument('--btc')
    parser.add_argument('--grid',choices=['234','135'],help='Equal thirds, targets in net risk units, no trailing')
    parser.add_argument('--swing',action='store_true',help='Use a confirmed pivot as initial stop')
    parser.add_argument('--lock',action='store_true',help='Move grid stop once to break-even after first fill')
    parser.add_argument('--utc-pm',action='store_true',help='Only allow new entries from 12:00 UTC until midnight')
    parser.add_argument('--local',choices=MODES,help='Experimental minute entry without legacy scoring')
    parser.add_argument('--daily-cap',type=int,default=0,help='Replay only: maximum new positions per Moscow day')
    parser.add_argument('--three',action='store_true',help='Experimental 3-touch preset: SL 1%, TP1 2%, trail 0.5%')
    parser.add_argument('--sloped',action='store_true')
    parser.add_argument('--lookback',type=int,default=180)
    parser.add_argument('--hold',type=int,default=0,help='0 disables timeout')
    parser.add_argument('--score',type=int,default=80)
    for name,value in [('offset',2),('min-natr',MIN_NATR),('entry',5),('take',5),('exit',5),
                       ('slip',1),('trail',.3),('stop',.5),('target',1)]:
        parser.add_argument('--'+name,type=float,default=value)
    args=parser.parse_args()
    if not (0<args.offset<=20 and 125<=args.lookback<=1000 and
            0<=args.score<=90 and args.min_natr>=0):
        parser.error('Invalid offset, history, score or volatility')
    if args.daily_cap<0 or (args.daily_cap and args.mode!='replay'):
        parser.error('--daily-cap applies to replay only')
    if args.local:
        if args.three or args.sloped or args.swing:
            parser.error('--local cannot use --three, --sloped or --swing')
        args.lookback,args.score=20,0
    if args.three:
        if args.sloped or args.hold:
            parser.error('--three requires horizontal levels and no timeout')
        args.lookback,args.stop,args.target,args.trail=362,1,2,.5
    if (args.grid and args.hold) or (args.lock and not args.grid):
        parser.error('--grid requires no timeout and --lock requires --grid')
    rules=Rules(args.entry,args.take,args.exit,args.slip,args.trail,args.stop,args.target,
                hold=args.hold,grid=tuple(map(int,args.grid or '')),lock=args.lock,swing=args.swing)
    args.rules=rules
    if args.mode=='replay':
        if not args.csv:
            parser.error('--csv required')
        data={Path(path).stem:read(path) for path in args.csv}
        if len(data)!=len(args.csv):
            parser.error('Provide unique symbol filenames')
        replay(data,args,rules,read(args.btc) if args.btc else data.get('BTCUSDT'))
    else:
        while True:
            scan(args)
            if args.mode=='scan':
                break
            time.sleep(61-time.time()%60)
