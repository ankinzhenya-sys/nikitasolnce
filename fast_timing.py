"""One fixed pattern, alternative trigger prices and constant total size."""
from fast_test import read, run, Rules, save

def compare():
    results=[]
    for period in ('main','past'):
        files,signals,counts=read(period)
        for label,index in [('grid',None),('before',0),('level',1),('beyond',2)]:
            candidates=[]
            for i,n,s,d,tags,prices in signals:
                if 'press' not in tags:
                    continue
                if index is not None:
                    best=files[s][7*i+(1 if d==1 else 2)]
                    if d*(best-prices[index])<0:
                        continue
                    prices=(prices[index],)*3
                candidates.append((i,n,s,d,tags,prices))
            row,_,_=run(period,(files,candidates,counts),'press',Rules(stop=.3,target=.6,trail=.2))
            results.append(dict(trigger=label,**row))
    save('timing.csv',results)

if __name__=='__main__':
    compare()
