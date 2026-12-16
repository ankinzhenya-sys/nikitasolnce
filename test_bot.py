import unittest
from execution import Rules,Position
from bot import Bar,check,aggregate,trend,setup,MINUTE

def sample():
    b=[Bar(i*MINUTE,100 if i in (15,35) else 99,98,98.5,50000) for i in range(55)]
    return b+[Bar(i*MINUTE,99.55+.08*(i-55),99.35+.08*(i-55),99.5+.08*(i-55),50000) for i in range(55,60)]

class Tests(unittest.TestCase):
    def test_long(self):
        self.assertAlmostEqual(setup(sample(),1),99.98)
    def test_short(self):
        b=[Bar(x.time,200-x.low,200-x.high,200-x.close,x.volume) for x in sample()]
        self.assertAlmostEqual(setup(b,-1),100.02)
    def test_single(self):
        b=sample()
        b[15]=b[15]._replace(high=99)
        self.assertIsNone(setup(b,1))
    def test_gap(self):
        with self.assertRaises(ValueError):
            check(sample()[::2],MINUTE)
    def test_incomplete_candle(self):
        self.assertEqual(len(aggregate(sample()[:-1],5)),11)
    def test_trend(self):
        self.assertEqual(trend([Bar(i,i+2,i,i+1,1) for i in range(100)]),1)
    def test_expire(self):
        self.assertIsNone(Position.open(sample()[0],1,[101],Rules()))

    def test_timeout(self):
        p=Position(1,[100]*3,Rules(0,0,0,0,hold=5))
        for i in range(5):
            p.step(Bar(0,100,99.8,100,1))
        self.assertEqual((p.reason,p.pnl),('timeout',0))

    def test_old_level(self):
        from strategy import signal
        b=sample()
        old=b[:25]+[b[3]]*120+b[25:]
        self.assertIsNotNone(signal(old,1))
        self.assertIsNone(signal(old[-60:],1))

    def test_partial(self):
        p=Position.open(Bar(0,99.99,99.9,99.95,1),1,[99.98,100,100.02],Rules())
        self.assertEqual(p.fills,[99.98])
        self.assertAlmostEqual(p.nominal,5/3)

    def test_stop_first(self):
        p=Position(1,[100]*3,Rules())
        p.step(Bar(0,103,99,102,1))
        self.assertEqual(p.reason,'stop')
        self.assertAlmostEqual(p.pnl,-.030985)

    def test_half_and_trail(self):
        for d in [1,-1]:
            p=Position(d,[100]*3,Rules(0,0,0,0))
            p.step(Bar(0,100,100,100,1))
            for move in [1.1,2]:
                v=100+d*move
                p.step(Bar(0,v+.01,v-.01,v,1))
                self.assertAlmostEqual(p.qty,.025)
                self.assertIsNone(p.reason)
            stop=p.stop
            p.step(Bar(0,103,97,100,1))
            self.assertEqual(p.reason,'trail')
            self.assertAlmostEqual(p.pnl,.025+.025*d*(stop-100))

    def test_fee_floor(self):
        for d in [1,-1]:
            p=Position(d,[100]*3,Rules(trail=2))
            p.step(Bar(0,100,100,100,1))
            p.step(Bar(0,101,100,100,1) if d==1 else Bar(0,100,99,100,1))
            self.assertEqual(p.reason,'trail-close')
            self.assertAlmostEqual(p.stop,p.be)
            self.assertAlmostEqual(p.pnl,2.5*(.01-.0006-.0006*(1+d*.01)))

    def test_flow(self):
        from flow import measure
        book={'bids':[[99,3]],'asks':[[100,1]]}
        m=measure(book,book,[dict(p=100,q=1,m=False,f=1,l=2)],1,1)
        self.assertEqual(m['absorption_usdt'],100)
        self.assertEqual(m['cvd_base'],1)
        self.assertEqual(m['trades_per_sec'],2)

    def test_parallel(self):
        from bot import read,replay
        from types import SimpleNamespace
        from contextlib import redirect_stdout
        import io
        b=read('synthetic.csv')
        args=SimpleNamespace(lookback=180,score=0,offset=2,sloped=False,min_natr=0)
        with redirect_stdout(io.StringIO()):
            result=replay({'A':b,'B':b},args,Rules())
        self.assertEqual(result['trades'],2)

    def test_scanner_all(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from bot import scan
        symbols=[dict(symbol=str(n),status='TRADING',contractType='PERPETUAL',
                      quoteAsset='USDT',quoteVolume=50000001) for n in range(13)]
        def api(path):
            return {'exchangeInfo':dict(symbols=symbols),'time':dict(serverTime=0),
                    'ticker/24hr':symbols}[path]
        with patch('bot.get',api), patch('bot.bars',return_value=sample()) as bars, patch('builtins.print'):
            scan(SimpleNamespace(min_natr=0))
        self.assertEqual(len([c for c in bars.call_args_list if c.args[1]=='1h']),14)

    def test_score(self):
        from strategy import signal
        b=sample()
        sig=signal(b,1)
        quiet=b[:-5]+[x._replace(volume=10) for x in b[-5:]]
        boosted=signal(quiet,1,btc=1,flow={'points':10})
        self.assertEqual(boosted.score,sig.score+25)
        self.assertEqual(boosted.entries,(99.98,100.,100.02))

    def test_legs_short(self):
        from strategy import signal
        b=[Bar(x.time,200-x.low,200-x.high,200-x.close,x.volume) for x in sample()]
        s=signal(b,-1)
        self.assertEqual(s.entries,(100.02,100.,99.98))
        self.assertEqual(len(Position.open(Bar(0,100.1,100,100,1),-1,s.entries,Rules()).fills),2)

    def test_majors_are_not_scanned(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from bot import scan,MIN_NATR
        markets=[dict(symbol=s,status='TRADING',contractType='PERPETUAL',
                      quoteAsset='USDT',quoteVolume=60000000)
                 for s in ('BTCUSDT','ETHUSDT','SOLUSDT','PENGUUSDT','SEIUSDT')]
        def api(path):
            return {'exchangeInfo':dict(symbols=markets),'time':dict(serverTime=0),
                    'ticker/24hr':markets}[path]
        with patch('bot.get',api), patch('bot.bars',return_value=sample()) as bars, patch('bot.natr',side_effect=[.49,.55]), patch('builtins.print'):
            scan(SimpleNamespace(min_natr=MIN_NATR))
        self.assertEqual([c.args[:2] for c in bars.call_args_list],
            [('PENGUUSDT','5m'),('SEIUSDT','5m'),('BTCUSDT','1h'),('SEIUSDT','1h')])

    def test_no_timeout(self):
        for d in (1,-1):
            p=Position(d,[100]*3,Rules())
            for i in range(90):
                self.assertIsNone(p.step(Bar(i,100.1,99.9,100,1)))
            self.assertAlmostEqual(p.mark(100),-.003)
            self.assertEqual(p.step(Bar(91,101,99,100,1)),'stop')

    def test_late_tp_and_trail(self):
        p=Position(1,[100]*3,Rules())
        for i in range(10):
            p.step(Bar(i,100.1,99.9,100,1))
        self.assertIsNone(p.step(Bar(11,101.2,100,101.1,1)))
        self.assertTrue(p.half)
        self.assertEqual(p.step(Bar(12,101.1,100,100,1)),'trail')
        self.assertGreater(p.pnl,0)

    def test_unclosed_position(self):
        from bot import read,replay
        from types import SimpleNamespace
        from contextlib import redirect_stdout
        import io
        b=read('synthetic.csv')[:6061]
        args=SimpleNamespace(lookback=180,score=0,offset=2,sloped=False,min_natr=0)
        with redirect_stdout(io.StringIO()):
            result=replay({'ALT':b},args,Rules())
        self.assertEqual(result['trades'],0)
        self.assertEqual(len(result['open_positions']),1)
        self.assertLess(result['equity'],result['balance'])
