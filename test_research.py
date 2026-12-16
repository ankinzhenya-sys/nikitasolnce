import unittest
from research import run, stats, month
from strategy import Signal, Bar

class ExperimentTests(unittest.TestCase):
    def event(self, symbol, minute, score=80):
        start=month(4)+minute*60000
        sig=Signal(100,(99.98,100,100.02),{'test':score},2,.4)
        bars=[Bar(start+i*60000,100.1,99.9,100,100) for i in range(5)]
        return start,symbol,1,sig,bars,.3

    def test_split(self):
        rows=run([self.event('A',-1),self.event('A',0)],month(4),month(7))
        self.assertEqual([x['start'] for x in rows],[month(4)])

    def test_no_overlap_and_immediate_reentry(self):
        events=[self.event('A',0),self.event('B',0),self.event('A',1),self.event('A',5)]
        rows=run(events,month(4),month(7))
        self.assertEqual(len(rows),3)
        self.assertAlmostEqual(stats(rows)[-1],-stats(rows)[-2])

    def test_filters(self):
        self.assertEqual(run([self.event('A',0,79)],month(4),month(7)),[])
        self.assertEqual(run([self.event('A',0)],month(4),month(7),minimum=.35),[])
