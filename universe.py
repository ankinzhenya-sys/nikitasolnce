"""Fixed cohort chosen before looking at trading results."""
from study import SYMS
from history import ROOT, download, ThreadPoolExecutor

NEW=tuple(t+'USDT' for t in (
    'AAVE UNI OP ARB NEAR DOT ICP FIL INJ APT '
    'TIA JTO JUP PYTH RENDER ONDO STX SAND GALA CRV '
    'LDO DYDX COMP ETC ALGO XLM HBAR POL ATOM FET '
    '1000SHIB 1000SATS ORDI BOME NOT').split())
MONTHS=[f'2026-{m:02}' for m in range(5,12)]
ALL=NEW+SYMS
assert len(set(ALL))==50

def fetch():
    ROOT.mkdir(exist_ok=True)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(download,[f'{s}-1m-{m}.zip' for s in (*ALL,'BTCUSDT') for m in MONTHS]))

if __name__=='__main__':
    fetch()
