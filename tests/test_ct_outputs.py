"""output 표를 맞게 만들고 필요한 것만 남기는지, 화면에 이름이 새지 않는지 본다."""
import csv
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import ct_outputs  # noqa: E402
from test_ct_tests import s  # noqa: E402

SIG = ct_outputs.SIG


def item(name, flag, named=True):
    """변수 하나: 첫째 표시, 둘째 표시(output), 10바이트 뒤 이름, 한참 뒤 같은 이름 한 번 더."""
    body = SIG + b'\x00' + b'\x11' * 24 + SIG + bytes([flag]) + b'\x00' * 10
    if named:
        body += s(name) + b'\x22' * 30 + s(name)
    return body + b'\x33' * 40


class CtOutputsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.tmp.name)
        # 0, 3, 6번은 꺼져 있고 나머지는 켜져 있다. 그 뒤에 값이 낯선 변수 하나와 이름 없는 표시 한 쌍이 있다.
        self.data = b'\x00\x01\x05a.b.c@' + s('secret.before') + b'\x44' * 20 + b''.join(
            item('secret.var_%d' % n, 2 if n % 3 else 0) for n in range(9)
        ) + item('secret.odd', 7) + item('', 2, named=False)
        self.path = os.path.join(self.tmp.name, 'secret_file')
        with open(self.path, 'wb') as f:
            f.write(self.data)

    def screen(self, *args):
        lines = ct_outputs.run(list(args))
        text = '\n'.join(lines)
        self.assertNotIn('secret', text.lower())
        self.assertLessEqual(len(lines), 40)
        self.assertTrue(all(len(ln) <= 120 for ln in lines))
        return text

    def rows(self, path=ct_outputs.CSV_NAME):
        with open(path, encoding='utf-8-sig', newline='') as f:
            return {r[0]: r[1] for r in list(csv.reader(f))[1:]}

    def test_list(self):
        text = self.screen('list', self.path)
        self.assertIn('변수 10개: output 찍음 6, 안 찍음 3, 알 수 없음 1', text)
        self.assertIn('표시에서 이름까지 거리: 10바이트 10곳', text)
        self.assertIn('이름이 뒤따르지 않는 표시 12곳의 값: 00 11곳, 02 1곳', text)
        rows = self.rows()
        self.assertEqual(len(rows), 10)
        self.assertNotIn('secret.before', rows)                       # 표시 앞의 이름은 그 표시의 것이 아니다
        self.assertEqual(rows['secret.var_0'], '안 찍음')
        self.assertEqual(rows['secret.var_1'], '찍음')
        self.assertEqual(rows['secret.var_8'], '찍음')
        self.assertTrue(rows['secret.odd'].startswith('알 수 없음'))

    def test_keep(self):
        with open('secret_keep.csv', 'w', encoding='cp949') as f:   # 엑셀이 저장한 표를 흉내 낸다
            f.write('이름,output\nsecret.var_1,찍음\n secret.var_4 ,찍음\nsecret.var_3,\n'
                    'secret.var_5,안 찍음\nsecret.nothing,\n\n')   # var_5 는 칸을 고쳐서 끄는 줄
        text = self.screen('keep', self.path, 'secret_keep.csv')
        for expected in ('켜져 있던 것 6개', '남김: 2개', '끔: 4개', '그대로 둠(이 도구는 켜지 않는다): 1개',
                         '파일에 없는 이름: 1개', '건드리지 않음: 1개', '그대로 남은 것: 1곳', '바꾼 것은 4바이트'):
            self.assertIn(expected, text)
        with open(self.path, 'rb') as f:
            self.assertEqual(f.read(), self.data)                      # 원본은 그대로
        out = os.path.join(ct_outputs.OUT_DIR, 'secret_file')
        with open(out, 'rb') as f:
            fixed = f.read()
        self.assertEqual(len(fixed), len(self.data))
        self.assertEqual(sum(a != b for a, b in zip(fixed, self.data)), 4)
        self.screen('list', out, 'secret_after.csv')
        after = self.rows('secret_after.csv')
        self.assertEqual([n for n, st in after.items() if st == '찍음'], ['secret.var_1', 'secret.var_4'])
        self.assertTrue(after['secret.odd'].startswith('알 수 없음'))
        with open(ct_outputs.MISSING_NAME, encoding='utf-8') as f:
            self.assertEqual(f.read(), 'secret.nothing')

    def test_keep_refuses(self):
        open('secret_empty.txt', 'w').close()
        self.assertIn('목록이 비어 있다', self.screen('keep', self.path, 'secret_empty.txt'))
        with open('secret_keep.txt', 'w', encoding='utf-8') as f:
            f.write('secret.var_1\n')
        self.assertIn('원본과 같다', self.screen('keep', self.path, 'secret_keep.txt', self.path))
        with open(self.path, 'rb') as f:
            self.assertEqual(f.read(), self.data)

    def test_look(self):
        first = self.data.find(SIG) + len(SIG)
        text = self.screen('look', self.path, str(first))
        self.assertIn('@%d 값 00. ' % first, text)
        self.assertIn('8바이트 22곳', text)
        self.assertIn('앞 2번째 문자열(28바이트 앞에서 끝남): fc(13)"a{6}.a{6}"', text)

    def test_bad_input(self):
        self.assertIn('바이트 하나로 읽히지 않는다', self.screen('look', self.path, '12'))
        self.assertIn('오류: 종류=', self.screen('list', self.path + '_secret_no'))
        self.assertIn('오류: 종류=', self.screen('look', self.path, 'secret'))
        self.assertIn('사용:', self.screen('keep', self.path))
        self.assertIn('사용:', self.screen())


if __name__ == '__main__':
    unittest.main()
