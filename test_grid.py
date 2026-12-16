import unittest
from execution import Rules,Position
from strategy import Bar,swing_stop
from grid_tape import execute

def bar(high=100,low=100,close=100):
    return Bar(0,high,low,close,1)

class GridTests(unittest.TestCase):
    def test_exact_net_ratio(self):
        for d in (1,-1):
            for levels in ((2,3,4),(1,3,5)):
                for n in (1,2,3):
                    r=Rules(3.25,1.3,5,2,grid=levels,swing=True)
                    p=Position(d,[100]*n,r,100-d*.73)
                    loss=Position(d,[100]*n,r,p.stop)
                    loss.step(bar(101,99))
                    self.assertAlmostEqual(loss.pnl,-p.risk)
                    p.step(bar())
                    self.assertEqual(p.step(bar(110,100,110) if d==1 else bar(100,90,90)),'grid')
                    self.assertAlmostEqual(p.pnl,-3*loss.pnl)
                    self.assertAlmostEqual(p.qty,0)

    def test_one_target_then_stop(self):
        for lock in (False,True):
            p=Position(1,[100]*3,Rules(grid=(2,3,4),lock=lock))
            initial=p.stop
            p.step(bar())
            v=p.targets[0]
            p.step(bar(v,100,v))
            self.assertEqual(p.hits,1)
            self.assertEqual(p.stop,p.be if lock else initial)
            self.assertEqual(p.step(bar(v,99)),'breakeven' if lock else 'stop')
            self.assertAlmostEqual(p.pnl,2*p.risk/3 if lock else 0)

    def test_stop_first(self):
        p=Position(-1,[100],Rules(grid=(2,3,4)))
        p.step(bar())
        self.assertEqual(p.step(bar(102,90)),'stop')
        self.assertEqual(p.hits,0)

    def test_swing(self):
        for d in (1,-1):
            b=[bar()]*60
            b[-3]=bar(100,99) if d==1 else bar(101,100)
            level=swing_stop(b,d,100)
            self.assertGreater(d*(100-level),1)
            b[-1]=bar(102,98)
            self.assertIsNone(swing_stop(b,d,100))
            self.assertIsNone(Position.open(bar(),d,[100],Rules(swing=True)))

    def test_tape(self):
        r=Rules(grid=(2,3,4))
        e=dict(d=1,entries=(100,100,100),start=0)
        status,_,hits,pnl=execute(e,[(0,100),(500,105)],r)
        self.assertEqual((status,hits),('grid',3))
        self.assertAlmostEqual(pnl,3*Position(1,[100]*3,r).risk)

    def test_partial_weight(self):
        r=Rules(grid=(2,3,4),weights=(.2,.3,.5))
        p=Position.open(bar(),1,[100,101,102],r)
        self.assertAlmostEqual(p.nominal,1)
        p.step(bar())
        p.step(bar(108,100,108))
        self.assertAlmostEqual(p.pnl,3*p.risk)

    def test_no_trailing_after_first(self):
        p=Position(1,[100]*3,Rules(grid=(2,3,4)))
        original=p.stop
        p.step(bar())
        p.step(bar(p.targets[1],100,100))
        self.assertEqual(p.hits,2)
        self.assertEqual(p.stop,original)
        p.step(bar(100,98))
        self.assertAlmostEqual(p.pnl,4*p.risk/3)
