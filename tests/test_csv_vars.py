import csv
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# input의 secret_u는 헤더에만 있고 값이 없다 → 목록에서 빠져야 함
FIRST = (
    "x\nx\n"
    ",<input>,a,b,secret_u,<expect>,a,<output>,a,x\n"
    "1,first,1,,,,9,,0,5\n"
    ",,,,,,,,,\n"
    "2,second,3,2,,,9,,,\n"
)
SECOND = (
    "x\nx\n"
    ",<output>,x,<input>,a\n"
    "1,only,,,7\n"
)


class CsvVarsTest(unittest.TestCase):
    def test_vars(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "secret_case.csv").write_text(FIRST, encoding="cp949")
            (d / "second.csv").write_text(SECOND, encoding="utf-8")
            (d / "drm.csv").write_bytes(b"SCDSA\x00\x01")
            (d / "result.csv").write_text("h,h\n1,2\n3,4\n5,6\n", encoding="utf-8")   # 다른 도구의 결과
            r = subprocess.run([sys.executable, str(ROOT / "tools" / "csv_vars.py"), str(d)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               env={**os.environ, "PYTHONIOENCODING": "utf-8"})
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("secret", r.stdout)          # 화면에 파일·변수 이름이 찍히지 않음
            self.assertIn("파일 2개, 변수 5개", r.stdout)
            self.assertIn("DRM", r.stdout)
            self.assertIn("형식이 아님", r.stdout)
            with (d / "vars.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows, [
                ["섹션", "변수", "사용 파일 수", "사용 케이스 수"],
                ["input", "a", "2", "3"],
                ["input", "b", "1", "1"],
                ["expect", "a", "1", "2"],
                ["output", "a", "1", "1"],
                ["output", "x", "1", "1"],       # 둘째 파일의 x는 값이 없어 세지 않음
            ])


if __name__ == "__main__":
    unittest.main()
