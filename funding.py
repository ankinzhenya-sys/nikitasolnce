"""Estimate funding on the remaining quantity from historical Binance rates."""
import csv, io, zipfile
from datetime import datetime, timezone
from history import ROOT, download, ThreadPoolExecutor

def key(t):
    return datetime.fromtimestamp(t/1000,timezone.utc).strftime('%Y-%m')

def records(file):
    with zipfile.ZipFile(ROOT/file) as z:
        with z.open(z.namelist()[0]) as stream:
            for r in csv.reader(io.TextIOWrapper(stream)):
                if r[0].isdigit():
                    yield r

def load_rates(pair):
    s,m=pair
    name=f'{s}-fundingRate-{m}.zip'
    download(name)
    # The timestamp can lag the settlement boundary by milliseconds.
    return {(int(r[0])//60000)*60000:float(r[2]) for r in records(name)}

def load_marks(task):
    (s,m),times=task
    name=f'{s}-mark-1m-{m}.zip'
    download(name)
    return {int(r[0]):float(r[1]) for r in records(name) if int(r[0]) in times}

def prepare(positions):
    # All USD-M funding settlements fall at whole UTC hours.
    times={}
    for s,t in positions:
        times.setdefault((s,key(t)),set()).add(t)
    funding={}
    with ThreadPoolExecutor(6) as pool:
        rates=dict(zip(times,pool.map(load_rates,times)))
        needed={pair:ts.intersection(rates[pair]) for pair,ts in times.items()}
        tasks=[(pair,ts) for pair,ts in needed.items() if ts]
        for (pair,ts),marks in zip(tasks,pool.map(load_marks,tasks)):
            for t in ts:
                funding[pair[0],t]=(rates[pair][t],marks[t])
    return funding

def credit(d,qty,rate,mark):
    return -d*qty*rate*mark
