import unittest
from unittest.mock import patch
from wide import MODES,walk,apply_funding
from funding import prepare, credit

class FundingTests(unittest.TestCase):
    def test_signed_payment(self):
        self.assertAlmostEqual(credit(1,2,.001,100),-.2)
        self.assertAlmostEqual(credit(-1,2,.001,100),.2)
        self.assertAlmostEqual(credit(1,2,-.001,100),.2)

    def test_partial_before_settlement(self):
        e=dict(entries=[100]*3,start=3480000,symbol='X',d=1,natr=.6,anchor=None,
               bars=[(3480000,100,100,100,1),(3540000,102.5,100,102.5,1),
                     (3600000,105,102,105,1)],end_sample=False)
        row=walk(e,MODES['equal'])
        self.assertEqual(row['hits'],3)
        apply_funding(row,{('X',3600000):(.001,102)})
        self.assertAlmostEqual(row['funding'],-.05*2/3*102*.001)
        self.assertAlmostEqual(row['net'],row['pre_funding']+row['funding'])

    def test_settlement_at_entry_ignored(self):
        e=dict(entries=[100]*3,start=3600000,symbol='X',d=-1,natr=1,anchor=None,
               bars=[(3600000,102,99,100,1)],end_sample=False)
        row=walk(e,MODES['equal'])
        self.assertEqual(row['qty_payments'],[])

    def test_bound(self):
        e=dict(entries=[100]*3,d=1,anchor=98)
        self.assertIsNone(walk(e,MODES['bounded']))

    def test_only_settlement_hours(self):
        with patch('funding.load_rates',return_value={3600000:.01}),patch('funding.load_marks',return_value={3600000:3}):
            self.assertEqual(prepare({('X',3600000),('X',7200000)}),{('X',3600000):(.01,3)})

    def test_entry_boundary(self):
        from types import SimpleNamespace
        from bot import entry_time_allowed
        args=SimpleNamespace(utc_pm=True)
        self.assertFalse(entry_time_allowed(43200000-1,args))
        self.assertTrue(entry_time_allowed(43200000,args))
        self.assertTrue(entry_time_allowed(86400000-1,args))
        self.assertFalse(entry_time_allowed(86400000,args))
        self.assertTrue(entry_time_allowed(0,SimpleNamespace()))

    def test_cross_midnight_funding(self):
        e=dict(entries=[100]*3,start=86340000,symbol='X',d=-1,natr=1,anchor=None,
               bars=[(86340000,100,100,100,1),(86400000,102,98,100,1)],end_sample=False)
        row=walk(e,MODES['trail'])
        apply_funding(row,{('X',86400000):(.001,100)})
        self.assertAlmostEqual(row['funding'],.005)
        self.assertEqual(row['reason'],'stop')
