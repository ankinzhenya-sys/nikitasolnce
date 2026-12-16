"""Fixed altcoin watchlist; entry filters use only closed candles."""
from concurrent.futures import ThreadPoolExecutor
from research import (SYMBOLS,EXTRA,load,month,aggregate,btc_trend,candidates,run,stats,Rules)
import csv
from pathlib import Path
from bot import MAJORS, MIN_NATR
from history import download,MONTHS,ROOT
from collections import Counter
from statistics import median

WATCH=tuple(s+'USDT' for s in '1000BONK 1000FLOKI PENGU DASH PIPPIN ENA WLD VIRTUAL TRUMP ZEC SEI'.split())

def fetch():
    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(download,[f'{s}-1m-{m}.zip' for s in ('BTCUSDT',)+EXTRA+WATCH for m in MONTHS]))

def evaluate():
    Path("reports").mkdir(exist_ok=True)
    hours=aggregate(load(SYMBOLS[0]),60)
    btc=[btc_trend(hours[max(0,i-200):i]) for i in range(len(hours))]
    events=[]
    for s in EXTRA+WATCH:
        assert s not in MAJORS
        found=list(candidates(s,load(s),btc,minimum=MIN_NATR))
        events.extend(found)
        print(s,len(found),flush=True)
    events.sort()
    print('trades wins tp1 gross fees slip net drawdown')
    for first,last in [(1,4),(4,7)]:
        for name,score,minimum,r in [('base',80,.5,Rules(hold=5)),('active',70,.5,Rules(hold=5)),
                                    ('fast',70,.5,Rules(hold=5,stop=.3,target=.7,trail=.2)),
                                    ('higher',70,.8,Rules(hold=5))]:
            rows=run(events,month(first),month(last),score=score,minimum=minimum,rules=r)
            print(first,name,stats(rows),Counter(row['reason'] for row in rows))
            if not rows:
                continue
            print('median natr,median mfe',median(row['natr'] for row in rows),
                  median(row['mfe5_pct'] for row in rows))
            if name=='base':
                print(Counter(r['symbol'] for r in rows))
            with open(f'reports/alts-Q{1 if first==1 else 2}-{name}.csv','w',newline='') as f:
                out=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
                out.writeheader()
                out.writerows(rows)

if __name__=='__main__':
    fetch()
    evaluate()
