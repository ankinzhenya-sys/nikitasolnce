"""Cache every touched trigger and count unfilled setups separately."""
from array import array
from collections import Counter
import json
from concurrent.futures import ProcessPoolExecutor
from fast_data import CACHE, bounds, ALL
from fast_entry import local_setup, MODES
from strategy import Bar

def load(period,s):
    data=array('d')
    with (CACHE/f'{period}-{s}.bin').open('rb') as f:
        data.frombytes(f.read())
    return data

def extract(task):
    period,s=task
    start,end=bounds(period)
    data=load(period,s)
    assert len(data)==((end-start)//60000+60)*7
    counts=Counter()
    events=[]
    for i in range(60,len(data)//7):
        o,h,l,c,v,d,n=data[i*7:i*7+7]
        counts['minutes']+=1
        if v<=50e6:
            continue
        counts['volume']+=1
        if n<.5:
            continue
        counts['natr']+=1
        if not d:
            continue
        d=int(d)
        counts['trend']+=1
        # All three setups require the last close to advance vs either
        # the previous close or that two minutes earlier.
        if d*data[7*i-4]<=min(d*data[7*i-11],d*data[7*i-18]):
            continue
        b=[Bar(0,*data[j+1:j+4],0) for j in range((i-20)*7,i*7,7)]
        chosen=False
        for mode in MODES[:3]:
            sig=local_setup(b,d,mode)
            if not sig:
                continue
            labels=[mode]
            if not chosen:
                chosen=True
                labels.append('combined')
            for label in labels:
                counts[label]+=1
            if (h if d==1 else -l)<d*sig.entries[0]:
                continue
            events.append((i,d,n,labels,sig.entries))
    (CACHE/f'{period}-{s}.json').write_text(json.dumps((counts,events)))
    print(s,len(events),flush=True)

def build(period,symbols=ALL):
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(extract,[(period,s) for s in symbols]))

if __name__=='__main__':
    for p in ('main','past'):
        build(p)
