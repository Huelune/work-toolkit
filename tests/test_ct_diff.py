"""달라진 곳이 맞게 나오는지, 화면에 이름이 글자로도 16진수로도 새지 않는지 본다."""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import ct_diff  # noqa: E402
from test_ct_tests import s  # noqa: E402

HEX_SECRET = ' '.join('%02x' % c for c in b'secret')


class CtDiffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.tmp.name)

    def write(self, name, data):
        p = os.path.join(self.tmp.name, name)
        with open(p, 'wb') as f:
            f.write(data)
        return p

    def screen(self, a, b):
        lines = ct_diff.run(a, b)
        text = '\n'.join(lines)
        self.assertNotIn('secret', text.lower())
        self.assertNotIn(HEX_SECRET, text)
        self.assertLessEqual(len(lines), 40)
        self.assertTrue(all(len(ln) <= 120 for ln in lines))
        return text

    def test_removed_item_and_count(self):
        head = b'\x00\x01\x05a.b.c@'
        item = lambda name, flag: b'\xf7\x00' + s(name) + bytes([flag])
        a = head + b'\x03' + item('secret_one', 1) + item('secret_two', 1) + item('secret_xyz', 1) + b'\xff'
        b = head + b'\x02' + item('secret_one', 1) + item('secret_xyz', 0) + b'\xff'
        text = self.screen(self.write('secret_a', a), self.write('secret_b', b))
        self.assertIn('차이 -15', text)
        self.assertIn('전: 03', text)
        self.assertIn('후: 02', text)
        self.assertIn('fc(10)"a{6}_a{3}"', text)

    def test_large_repetitive_file_is_fast(self):
        item = lambda n: b'\xf7\x00' + s('secret_%05d' % n) + b'\x00' * 40 + b'\x01'
        a = b'\x00\x01\x05a.b.c@' + b''.join(item(n) for n in range(4000))
        b = a.replace(item(1234), b'').replace(item(3000), item(3000)[:-1] + b'\x00')
        start = time.time()
        text = self.screen(self.write('secret_a', a), self.write('secret_b', b))
        self.assertLess(time.time() - start, 5)
        self.assertIn('달라진 곳 2군데', text)
        self.assertIn('전: 01', text)

    def test_many_regions_and_missing(self):
        a = bytes(range(0, 200, 2)) * 2
        b = bytes(x ^ (x % 7 == 0) for x in a)
        self.assertIn('그 밖에', self.screen(self.write('secret_a', a), self.write('secret_b', b)))
        self.assertIn('오류: 종류=', self.screen(self.write('secret_a', a), os.path.join(self.tmp.name, 'secret_no')))


if __name__ == '__main__':
    unittest.main()
