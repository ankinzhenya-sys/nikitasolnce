"""Reproduce the original four-month result with a different symbol cohort."""
from wide import build,run
from universe import ALL, ROOT, download, ThreadPoolExecutor
from experiments import BLIND

def past(symbols):
    build(symbols,BLIND,(360,),'past-')

if __name__=='__main__':
    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(download,[f'{s}-1m-{m}.zip' for s in (*ALL,'BTCUSDT') for m in BLIND]))
    past(ALL)
    run(ALL,(360,),'past-')
