import unittest,math
from src.cat import state,truth,parity,make,estimates
class CAT(unittest.TestCase):
    def test_exact(self):
        self.assertAlmostEqual(truth(12,state(12,'ghz')),1)
        self.assertAlmostEqual(truth(12,state(12,'product')),.5)
        self.assertAlmostEqual(truth(12,state(12,'zero')),.5)
    def test_normalized(self):
        for k in ['ghz','product','zero']: self.assertAlmostEqual(sum(abs(a)**2 for a in state(12,k).values()),1)
    def test_alias(self):
        s=state(12,'product');self.assertTrue(all(abs(parity(12,s,k*math.pi/6)-1)<1e-12 for k in range(6)))
        self.assertGreater(estimates(make(43,'product','alias')[0]),1)
    def test_full_grid(self):
        for k in ['ghz','product','zero']:
            self.assertAlmostEqual(estimates(make(3,k,'none')[0]),truth(12,state(12,k)),delta=.025)
    def test_gain(self):self.assertGreater(estimates(make(3,'ghz','gain')[0]),1)
    def test_counts(self):
        d,_=make(3,'ghz','none');self.assertTrue(all(r['plus']+r['minus']==4096 for r in d['parity']))
    def test_repeat(self):self.assertEqual(make(3,'ghz','none'),make(3,'ghz','none'))
if __name__=='__main__':unittest.main()
