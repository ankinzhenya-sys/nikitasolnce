import unittest
from bot import Bar,check,simulate,aggregate,trend,setup,MINUTE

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
    def test_stop_first(self):
        self.assertAlmostEqual(simulate([Bar(0,103,99,102,1)],1,100,12)[1],-.031)
    def test_grid(self):
        self.assertAlmostEqual(simulate([Bar(0,100,98,99,1)]*2,-1,100,12)[1],.069)
    def test_gap(self):
        with self.assertRaises(ValueError):
            check(sample()[::2],MINUTE)
    def test_partial(self):
        self.assertEqual(len(aggregate(sample()[:-1],5)),11)
    def test_trend(self):
        self.assertEqual(trend([Bar(i,i+2,i,i+1,1) for i in range(100)]),1)
    def test_expire(self):
        self.assertIsNone(simulate(sample(),1,101,12))
    def test_timeout(self):
        self.assertEqual(simulate([Bar(0,100,99.8,100,1)]*6,1,100,0),(5,0))
