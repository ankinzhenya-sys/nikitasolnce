import unittest
from experiments import quality, simulate, summary
from strategy import Bar

class Experiments(unittest.TestCase):
    def test_quality_mirrors(self):
        bars=[Bar(i,99.5,98.5,99,1) for i in range(362)]
        for i in (85,160,301):
            bars[i]=Bar(i,100,99,99.8,1)
        for i,p in [(100,96),(180,97),(303,98)]:
            bars[i]=Bar(i,p+.1,p-.1,p,1)
        q=quality(bars,1,100)
        self.assertEqual({k for k,v in q.items() if not v},{'four','five'})
        self.assertEqual(q,quality([Bar(x.time,200-x.low,200-x.high,200-x.close,1) for x in bars],-1,100))
        bars[30]=Bar(30,101,100,100.5,1)
        self.assertFalse(quality(bars,1,100)['clear'])

    def test_cost_sensitivity(self):
        event=dict(d=1,entries=[100]*3,start=1,symbol='A',
                   bars=[[1,100,99.9,100,1],[2,101.2,100,101.1,1],[3,101.1,100,100.2,1]])
        rows=[simulate(event,3,k) for k in ('free','mixed','discount','base','stress')]
        self.assertTrue(all(r['tp1'] for r in rows))
        self.assertTrue(all(x['net']>y['net'] for x,y in zip(rows,rows[1:])))
        self.assertEqual(rows[0]['net'],rows[0]['gross'])
        self.assertIsNone(summary([])['mean'])

    def test_tape_stop_before_next_entry(self):
        from audit import execute
        e=dict(entries=[99.98,100,100.02],start=0,d=1)
        result=execute(e,[(0,99.98),(8,98),(20,101)])
        self.assertEqual((result['legs'],result['status']),(1,'stop'))

    def test_tape_short(self):
        from audit import execute
        e=dict(entries=[100.02,100,99.98],start=0,d=-1)
        result=execute(e,[(0,99.98),(8,97),(10,98)])
        self.assertEqual((result['legs'],result['status']),(3,'trail'))
        self.assertGreater(result['net'],0)

    def test_no_flow_request(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from bot import scan
        from test_bot import sample
        market=dict(symbol='XYZUSDT',status='TRADING',contractType='PERPETUAL',
                    quoteAsset='USDT',quoteVolume=60e6,filters=[dict(filterType='MIN_NOTIONAL',notional=1)])
        def api(path,**params):
            return {'exchangeInfo':{'symbols':[market]},'time':{'serverTime':0},
                    'ticker/24hr':[market],'ticker/bookTicker':{'bidPrice':99.95,'askPrice':99.96}}[path]
        with patch('bot.get',api), patch('bot.bars',return_value=sample()), patch('bot.trend',return_value=1), patch('builtins.print') as output:
            scan(SimpleNamespace(min_natr=0,lookback=180,offset=2,sloped=False,score=0))
        self.assertIn('WATCH',output.call_args.args[0])

    def test_midnight(self):
        from audit import windows
        from unittest.mock import patch
        with patch('audit.download'), patch('audit.prints',side_effect=[[(86399999,10)],[(86400001,11)]]):
            self.assertEqual(list(windows('TEST',86399000,86401000)),[(86399999,10),(86400001,11)])
