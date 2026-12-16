"""Generate artificial candles for a smoke test only."""
import csv
from test_bot import sample

with open('synthetic.csv','w') as stream:
    writer=csv.writer(stream)
    writer.writerow(['time','high','low','close','quote_volume'])
    for i in range(6000):
        p=80+i*.003
        writer.writerow([i*60000,p+.45,p-.45,p,50000])
    for x in sample():
        writer.writerow([6000*60000+x.time,*x[1:]])
    for i in range(6060,6070):
        writer.writerow([i*60000,100.1 if i==6060 else 103,99.8,100,50000])
