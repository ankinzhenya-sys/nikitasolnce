"""Exploratory experiment only. Does not change the live scanner."""
from research import (load, SYMBOLS, EXTRA, aggregate, btc_trend, month,
                      candidates, run, Rules, stats)

if __name__=='__main__':
    hours=aggregate(load(SYMBOLS[0]),60)
    btc=[btc_trend(hours[max(0,i-200):i]) for i in range(len(hours))]
    events=[]
    for s in SYMBOLS[1:]+EXTRA:
        bars=load(s)
        cut=(month(4)-bars[0].time)//60000
        events.extend(candidates(s,bars[:cut],btc,confirmed=True))
    events.sort()
    print('confirmed candidates',len(events))
    for score in [70,80]:
        for hold in [5,15]:
            rows=run(events,month(1),month(4),score=score,rules=Rules(hold=hold))
            print('score',score,'hold',hold,stats(rows))
