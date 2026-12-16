"""Measure signed follow-through independently of live exit settings."""
from fast_test import *
from statistics import mean

def evaluate():
    output=[]
    for period in ('main','past'):
        files,signals,_=read(period)
        start,end=bounds(period)
        for mode in MODES:
            results=[]
            for i,_,s,d,labels,prices in signals:
                if mode not in labels:
                    continue
                t=start+(i-60)*MIN
                if local_day(t)<=local_day(start) or local_day(t)>=local_day(end):
                    continue
                b=files[s]
                o,h,l=b[i*7:i*7+3]
                fills=[d*max(d*o,d*p) for p in prices if d*((h if d==1 else l)-p)>=0]
                avg=len(fills)/sum(1/p for p in fills)
                results.append([10000*d*(b[7*(i+k-1)+3]/avg-1) for k in (1,3,5,10)])
            row=dict(period=period,mode=mode,signals=len(results))
            for k,values in zip((1,3,5,10),zip(*results)):
                row[f'mean_{k}m_bp']=round(mean(values),3)
                row[f'over12_{k}m_pct']=round(100*sum(x>12 for x in values)/len(values),2)
            output.append(row)
    save('edge.csv',output)

if __name__=='__main__':
    evaluate()
