"""화면 출력에 파일 이름·값이 새지 않는지, 구조는 제대로 나오는지 본다."""
import os
import struct
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import probe  # noqa: E402


def utf(s):
    b = s.encode('utf-8')
    return struct.pack('>H', len(b)) + b


def classdesc(name, fields):
    body = b'r' + utf(name) + b'\x00' * 8 + b'\x02' + struct.pack('>H', len(fields))
    for fname, t in fields:
        body += t[:1].encode() + utf(fname) + (b't' + utf(t) if t[0] in 'L[' else b'')
    return body + b'xp'


JAVA = (b'\xac\xed\x00\x05s'
        + classdesc('com.codescroll.Foo', [('count', 'I'), ('name', 'Ljava/lang/String;')])
        + b'\x00\x00\x00\x01t' + utf('secret_case')
        + b's' + classdesc('secretpkg.SecretThing', [('secretField', 'I')]))


class ProbeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, 'secret_dir')
        os.mkdir(self.dir)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.tmp.name)

    def write(self, name, data):
        p = os.path.join(self.dir, name)
        with open(p, 'wb') as f:
            f.write(data)
        return p

    def screen(self, target):
        lines = probe.run(target)
        text = '\n'.join(lines)
        self.assertNotIn('secret', text.lower())
        self.assertLessEqual(len(lines), 40)
        self.assertTrue(all(len(ln) <= 120 for ln in lines))
        return text

    def test_java(self):
        text = self.screen(self.write('secret_case.utest', JAVA))
        self.assertIn('java 직렬화', text)
        self.assertIn('com.codescroll.Foo { count:int, name:String }', text)
        self.assertIn('문자열 전체 일치 1', text)

    def test_zip_xml(self):
        p = os.path.join(self.dir, 'secret_case.zip')
        with zipfile.ZipFile(p, 'w') as z:
            z.writestr('secret_entry.xml', '<root><t name="secret_case">secret text</t></root>')
        text = self.screen(p)
        self.assertIn('/root/t x1 @name +글  <== 파일명이 여기 있음: @name', text)

    def test_json_text_binary(self):
        self.screen(self.write('secret_a.json', b'{"tests": [{"name": "secret_a"}]}'))
        self.screen(self.write('secret_b.txt', 'secret 줄\n둘째 secret\n'.encode('utf-8')))

    def test_binary(self):
        def s32(s):
            return struct.pack('<I', len(s)) + s.encode()
        data = b'\x01\x02\x00\x07' + s32('secret_c') + b'\xff\xfe\x00' + s32('dir/secret_c.c') + bytes(range(256))
        text = self.screen(self.write('secret_c.bin', data))
        self.assertIn('u32LE 길이 2', text)
        self.assertIn('<== 파일명과 같음', text)
        self.assertIn('a{3}/a{6}_a.a  <== 파일명 포함', text)

    def test_folder(self):
        self.write('secret_case.utest', JAVA)
        self.write('testinfo.export', b'<info><item file="secret_case.utest"/></info>')
        text = self.screen(self.dir)
        self.assertIn('.utest', text)
        self.assertIn('/info/item x1 @file', text)

    def test_many_lines_and_missing(self):
        many = b'\xac\xed\x00\x05' + b''.join(
            b's' + classdesc('com.codescroll.C%d' % i, [('f', 'I')]) for i in range(80))
        self.assertIn('줄 생략', self.screen(self.write('secret_many.utest', many)))
        self.assertIn('오류: 종류=', self.screen(os.path.join(self.dir, 'secret_missing.utest')))


if __name__ == '__main__':
    unittest.main()
