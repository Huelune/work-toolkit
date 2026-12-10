"""표가 맞게 나오는지, 화면에 이름이 새지 않는지 본다."""
import csv
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import ct_tests  # noqa: E402


def s(text):
    body = b''.join(bytes([ord(c)]) if ord(c) < 255 else b'\xff' + ord(c).to_bytes(2, 'little') for c in text)
    return b'\xfc' + bytes([len(text)]) + body


def ct_file(strings):
    cls = b'com.codescroll.ut.Thing'
    return b'\x00\x01' + bytes([len(cls)]) + cls + b'@\x00\x10' + b'\xf7\x00'.join(s(x) for x in strings)


def body(stem, name):
    return ct_file(['1' * 20, '2' * 19, stem + '.c', '3' * 10, stem, 'secret_other', '0', name, 'secret_func'])


class CtTestsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.tmp.name)
        self.dir = os.path.join(self.tmp.name, 'secret_dir')
        os.mkdir(self.dir)

    def write(self, name, data):
        with open(os.path.join(self.dir, name), 'wb') as f:
            f.write(data)

    def run_tool(self, target):
        out = os.path.join(self.tmp.name, 'secret_out.csv')
        lines = ct_tests.run(target, out)
        text = '\n'.join(lines)
        self.assertNotIn('secret', text.lower())
        self.assertLessEqual(len(lines), 40)
        with open(out, encoding='utf-8-sig', newline='') as f:
            return text, {r[0]: r[1:] for r in list(csv.reader(f))[1:]}

    def test_folder(self):
        self.write('secret_a.utest', body('secret_a', 'SECRET_Name_001'))
        self.write('secret_b.utest', body('secret_b', 'secret_한글 이름'))
        self.write('secret_renamed.utest', body('secret_old', 'SECRET_Name_003'))
        self.write('secret_short.utest', ct_file(['secret_short', 'x']))
        self.write('secret_note.txt', b'secret text')
        text, rows = self.run_tool(self.dir)
        self.assertEqual(rows['secret_a.utest'], ['SECRET_Name_001', ''])
        self.assertEqual(rows['secret_b.utest'], ['secret_한글 이름', ''])
        self.assertEqual(rows['secret_renamed.utest'][0], 'SECRET_Name_003')
        self.assertIn('순서로 추정', rows['secret_renamed.utest'][1])
        self.assertIn('문자열 부족', rows['secret_short.utest'][1])
        self.assertNotIn('secret_note.txt', rows)
        self.assertIn('CT 테스트 파일 4개 (형식이 다른 파일 1개', text)
        self.assertIn('테스트 이름을 뽑음: 2개', text)
        self.assertIn('5번째 2개', text)
        self.assertIn('1자 2개', text)

    def test_default_output_is_cwd(self):
        self.write('secret_a.utest', body('secret_a', 'SECRET_Name_001'))
        old = os.getcwd()
        os.chdir(self.tmp.name)
        try:
            text = '\n'.join(ct_tests.run(self.dir))
            self.assertTrue(os.path.exists(os.path.join(self.tmp.name, ct_tests.OUT_NAME)))
        finally:
            os.chdir(old)
        self.assertIn('실행한 폴더의 ct_tests.csv', text)
        self.assertNotIn('secret', text.lower())

    def test_missing(self):
        text = '\n'.join(ct_tests.run(os.path.join(self.dir, 'secret_missing')))
        self.assertIn('오류: 종류=', text)
        self.assertNotIn('secret', text.lower())


if __name__ == '__main__':
    unittest.main()
