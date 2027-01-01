import unittest
from metrics import body,score
class Metrics(unittest.TestCase):
    def test_headers(self):
        self.assertAlmostEqual(body(dict(mbps=1,ttfb=500),125000),2)
        self.assertIsNone(body(dict(mbps=1,ttfb=995),125000))
    def test_median(self):
        samples=[dict(mbps=1,ttfb=x,body_mbps=3) for x in (100,120,500)]
        result=score(samples,1,[],131072)
        self.assertEqual(result['ms'],120)
        self.assertEqual(result['mbps'],3)
