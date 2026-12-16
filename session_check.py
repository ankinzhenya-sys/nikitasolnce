"""Fixed follow-up: Mar-May 2026, 35 additional contracts, 6h levels."""
from wide import build,run
from universe import NEW, ROOT, download, ThreadPoolExecutor

MONTHS=[f'2026-{m:02}' for m in range(2,6)]
if __name__=='__main__':
    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(9) as pool:
        list(pool.map(download,[f'{s}-1m-{m}.zip' for s in (*NEW,'BTCUSDT') for m in MONTHS]))
    build(NEW,MONTHS,(360,),'follow-')
    run(NEW,(360,),'follow-')
