import unittest
from unittest.mock import patch
from fast_entry import local_setup
from fast_test import run,local_day,DAY,MIN,Rules
from strategy import Bar

class EntryTests(unittest.TestCase):
    def sample(self):
        bars=[Bar(i,99.8,98.8,99,1) for i in range(15)]
        bars[3]=Bar(3,100,99,99.2,1)
        bars[12]=Bar(12,100,99,99.5,1)
        return bars+[Bar(15+i,99.65+i*.07,99.28+i*.07,99.6+i*.07,1) for i in range(5)]

    def test_long_short_and_priority(self):
        b=self.sample()
        for d in (1,-1):
            if d<0:
                b=[Bar(x.time,200-x.low,200-x.high,200-x.close,1) for x in b]
            sig=local_setup(b,d,'press')
            self.assertAlmostEqual(sig.entries[0],100-.02*d)
            self.assertEqual(local_setup(b,d,'combined').entries,sig.entries)
            self.assertEqual(local_setup(b,d,'combined').points,{'pair':1})

    def test_no_trend(self):
        self.assertIsNone(local_setup(self.sample(),0,'press'))

    def test_reject_already_crossed(self):
        b=self.sample()
        b[-1]=Bar(19,100,99.9,100,1)
        self.assertIsNone(local_setup(b,1,'pair'))

    def test_midnight_moscow(self):
        self.assertEqual(local_day(21*60*MIN-1),0)
        self.assertEqual(local_day(21*60*MIN),1)

    @patch('fast_test.bounds',return_value=(0,3*DAY))
    def test_one_trade_per_grid_and_zero_days(self,_):
        i=60+21*60
        prices=(99.98,100,100.02)
        signals=[(i,-1,s,1,['pair'],prices) for s in ('A','B')]
        data=[0]*(i*7)+[100,101,99,100,0,0,0]
        source=({'A':data,'B':data},signals,{})
        stats,rows,days=run('test',source,'pair',Rules(),cap=1)
        self.assertEqual(stats['entries'],1)
        self.assertEqual(rows[0]['legs'],3)
        self.assertEqual(stats['limited'],1)
        self.assertEqual(list(days.values()),[1,0])

    @patch('fast_test.bounds',return_value=(0,3*DAY))
    def test_busy_symbol(self,_):
        i=60+21*60
        signals=[(i+j,-1,'A',1,['pair'],(99.98,100,100.02)) for j in (0,1)]
        data=[0]*(i*7)+[100,100.1,99.9,100,0,0,0]*3
        stats,_,_=run('test',({'A':data},signals,{}),'pair',Rules())
        self.assertEqual((stats['busy'],stats['marked']),(1,1))
