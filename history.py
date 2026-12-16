"""Fetch the fixed research sample from Binance public futures archives."""
import csv, hashlib, io, subprocess, zipfile, calendar
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from strategy import Bar

ROOT=Path('history')
SYMBOLS=('BTCUSDT','SOLUSDT','ETHUSDT','XRPUSDT','DOGEUSDT')
EXTRA=('1000PEPEUSDT','SUIUSDT','WIFUSDT','FARTCOINUSDT')
MONTHS=['2025-12']+['2026-%02d'%i for i in range(1,7)]

def download(name):
    symbol=name.split('-')[0]
    route=(f'monthly/markPriceKlines/{symbol}/1m' if '-mark-' in name else
           f'monthly/fundingRate/{symbol}' if '-fundingRate-' in name else
           f'daily/aggTrades/{symbol}' if '-aggTrades-' in name else
           f'monthly/klines/{symbol}/1m')
    remote=name.replace('-mark-', '-')
    url=f'https://data.binance.vision/data/futures/um/{route}/{remote}'
    dest=ROOT/name
    for suffix in ('.CHECKSUM',''):
        path=ROOT/(name+suffix)
        if not path.exists():
            data=subprocess.check_output(['curl','-fsSL','--retry','3','--max-time','60',url+suffix])
            path.write_bytes(data)
    if hashlib.sha256(dest.read_bytes()).hexdigest()!= (ROOT/(name+'.CHECKSUM')).read_text().split()[0]:
        raise ValueError(f'Checksum failed {name}')
    print('verified',name,flush=True)

def load(s):
    out=[]
    for month in MONTHS:
        y,m=map(int,month.split('-'))
        start=calendar.timegm((y,m,1,0,0,0))*1000
        with zipfile.ZipFile(ROOT/f'{s}-1m-{month}.zip') as z:
            with z.open(z.namelist()[0]) as stream:
                for r in csv.reader(io.TextIOWrapper(stream)):
                    if r[0]=='open_time':
                        continue
                    if int(r[0])!=start:
                        raise ValueError((s,month,start,r[0]))
                    out.append(Bar(start,*map(float,(r[2],r[3],r[4],r[7]))))
                    start+=60000
        if start!=calendar.timegm((y+(m==12),m%12+1,1,0,0,0))*1000:
            raise ValueError(f"Incomplete month {s} {month}")
    return out

if __name__=='__main__':
    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(download,[f'{s}-1m-{month}.zip' for s in SYMBOLS+EXTRA for month in MONTHS]))
