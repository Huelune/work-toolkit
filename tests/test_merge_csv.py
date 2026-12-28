import csv
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from test_ct_tests import body   # noqa: E402  가짜 CT 파일

SAMPLE = (
    "x\nx\n"
    ",<input>,a,b,<expect>,a,<output>,a,x\n"
    "1,first,1,,,9,,0,5\n"
    ",,,,,,,,\n"
    "2,second,3,2,,9,,,\n"
    "3,third,\"L1\nL2\",,,,,,\n"
)


def run(d, *opts):
    return subprocess.run([sys.executable, str(ROOT / "tools" / "merge_csv.py"), str(d), *opts],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})


class MergeCsvTest(unittest.TestCase):
    def test_no_sum_option(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "case.csv").write_text(SAMPLE, encoding="cp949")
            r = run(d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("합계 제외", r.stdout)
            with (d / "result.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows[0], ["test", "tc", "", "input", "expect", "output"])
            self.assertEqual(rows[1], ["case", "1", "first", "a : 1", "a : 9", "a : 0\nx : 5"])

    def test_sum_other_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "case.csv").write_text(SAMPLE, encoding="cp949")
            r = run(d, "--sum", "a", "--sum", "expect:a")
            self.assertEqual(r.returncode, 0, r.stderr)
            with (d / "result.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows[2][0], "case")          # 옵션이 없으면 파일명은 줄마다
            self.assertEqual(rows[0][6:], ["a 합", "a 합"])
            self.assertEqual(rows[1][6:], ["4", "18"])

    def test_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "secret_case.csv").write_text(SAMPLE, encoding="cp949")
            (d / "drm.csv").write_bytes(b"SCDSA\x00\x01")
            (d / "vars.csv").write_text("h,h\n1,2\n3,4\n5,6\n", encoding="utf-8")   # 다른 도구의 결과
            r = run(d, "--sum", "a", "--test-once")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("형식이 아님", r.stdout)
            self.assertNotIn("secret", r.stdout)          # 화면에 파일 이름이 찍히지 않음
            self.assertIn("파일 1개, 3줄", r.stdout)
            self.assertIn("DRM", r.stdout)
            with (d / "result.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            self.assertIn("숫자가 아닌 값: 1개", r.stdout)
            self.assertEqual(rows[0], ["test", "tc", "", "input", "expect", "output", "a 합"])
            # 합계(1+3)는 파일 첫 줄에만, 숫자가 아닌 값은 빼고 더함
            self.assertEqual(rows[1], ["secret_case", "1", "first", "a : 1", "a : 9", "a : 0\nx : 5", "4"])
            self.assertEqual(rows[2], ["", "2", "second", "a : 3\nb : 2", "a : 9", "", ""])
            self.assertEqual(rows[3], ["", "3", "third", "a : L1\nL2", "", "", ""])  # 셀 안 줄바꿈 유지

    def test_empty_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "case.csv").write_text(SAMPLE, encoding="cp949")
            r = run(d, "--empty=--")                      # 창은 '-'로 시작하는 값도 넘기도록 = 꼴로 준다
            self.assertEqual(r.returncode, 0, r.stderr)
            with (d / "result.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows[1][3:], ["a : 1", "a : 9", "a : 0\nx : 5"])    # 값이 있는 칸은 그대로
            self.assertEqual(rows[2][3:], ["a : 3\nb : 2", "a : 9", "--"])
            self.assertEqual(rows[3][3:], ["a : L1\nL2", "--", "--"])

    def test_cell_over_excel_limit(self):
        # 엑셀은 32,767자를 넘는 칸의 나머지를 아래 줄로 밀어낸다 → 넘친 신호는 빼고 개수만 적는다
        n = 3000
        sigs = [f"s{i}" for i in range(n)]
        text = ("x\nx\n,<input>," + ",".join(sigs) + ",<output>,o\n"
                "1,big," + ",".join(["123456789"] * n) + ",,7\n"
                "2,small,1" + "," * n + "\n")
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "case.csv").write_text(text, encoding="utf-8")
            r = run(d)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("[생략]", r.stdout)
            self.assertIn(": 1칸", r.stdout)
            with (d / "result.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            self.assertEqual(len(rows), 3)
            big = rows[1][3]
            self.assertLessEqual(len(big), 32767)
            self.assertTrue(big.startswith("s0 : 123456789\ns1 : 123456789\n"))
            kept = big.count(" : 123456789")
            self.assertTrue(big.endswith(f"\n… 엑셀 한 칸에 다 안 들어가 {n - kept}개 생략"), big[-60:])
            self.assertEqual(rows[1][5], "o : 7")                     # 같은 줄의 다른 칸은 그대로
            self.assertEqual(rows[2], ["case", "2", "small", "s0 : 1", "", ""])

    def test_utest_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            d, u = Path(tmp) / "secret_csv", Path(tmp) / "secret_utest"
            (u / "sub").mkdir(parents=True)
            d.mkdir()
            for name in ("a", "none", "dup", "guess", "bad"):
                (d / f"secret_{name}.csv").write_text(SAMPLE, encoding="cp949")
            (u / "sub" / "SECRET_A.utest").write_bytes(body("SECRET_A", "secret_이름"))   # 하위 폴더, 대소문자 다름
            (u / "secret_a.txt").write_text("x")                                         # 다른 확장자는 안 봄
            for folder in (u, u / "sub"):
                (folder / "secret_dup.utest").write_bytes(body("secret_dup", "secret_x"))
            (u / "secret_guess.utest").write_bytes(body("secret_old", "secret_y"))
            (u / "secret_bad.utest").write_bytes(b"")
            r = run(d, "--utest", str(u), "--test-once")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("secret", (r.stdout + r.stderr).lower())
            self.assertIn("테스트 이름을 적음: 파일 1개", r.stdout)
            self.assertEqual(r.stdout.count("[이름 없음]"), 4)
            with (d / "result.csv").open(encoding="utf-8-sig", newline="") as f:
                tests = [row[0] for row in csv.reader(f)][1:]
            self.assertEqual(tests[:3], ["secret_이름", "", ""])
            self.assertEqual([t for t in tests[3:] if t], ["secret_bad", "secret_dup", "secret_guess", "secret_none"])

            r = run(d, "--utest", str(u / "secret_missing"))
            self.assertEqual(r.returncode, 2)
            self.assertIn("찾을 수 없음", r.stderr)
            self.assertNotIn("secret", r.stderr)

    def test_sort_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for stem, name in (("a", "T_10"), ("b", "t_2"), ("c", "T_1"), ("a0", None)):
                (d / f"{stem}.csv").write_text(SAMPLE, encoding="cp949")
                if name:
                    (d / f"{stem}.utest").write_bytes(body(stem, name))
            r = run(d, "--utest", str(d), "--sort-name", "--test-once", "--sum", "a")
            self.assertEqual(r.returncode, 0, r.stderr)
            with (d / "result.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))[1:]
            self.assertEqual([x[0] for x in rows if x[0]], ["T_1", "t_2", "T_10", "a0"])   # 이름 없는 파일은 맨 뒤
            self.assertEqual([x[1] for x in rows], ["1", "2", "3"] * 4)                     # 파일 안의 순서는 그대로
            self.assertEqual([x[6] for x in rows], ["4", "", ""] * 4)                       # 합계도 함께 옮겨짐

            r = run(d, "--sort-name")
            self.assertEqual(r.returncode, 2)
            self.assertIn(".utest 폴더가 필요함", r.stderr)

    def test_by_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name in ("secret_a", "secret_b"):
                (d / name).mkdir()
                (d / name / "case.csv").write_text(SAMPLE, encoding="cp949")
            (d / "empty").mkdir()                                       # 테스트 CSV가 없는 폴더
            (d / "top.csv").write_text(SAMPLE, encoding="cp949")        # 입력 폴더 바로 안의 CSV는 안 읽음
            (d / "secret_b.csv").write_text(SAMPLE, encoding="cp949")   # 같은 이름의 입력 파일 → 덮어쓰지 않음
            for _ in range(2):                                          # 두 번째는 지난 결과를 덮어씀
                r = run(d, "--by-folder")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertNotIn("secret", r.stdout)                    # 화면에 폴더 이름이 찍히지 않음
                self.assertIn("파일 1개, 3줄", r.stdout)
                self.assertIn("결과 파일이 아님 → 옮기거나 이름을 바꾼 뒤 다시 실행: 1개", r.stdout)
                self.assertIn("테스트 CSV가 없는 폴더: 1개", r.stdout)
                self.assertIn("폴더별 csv 1개", r.stdout)
            with (d / "secret_a.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows[1], ["case", "1", "first", "a : 1", "a : 9", "a : 0\nx : 5"])
            self.assertEqual(len(rows), 4)
            self.assertEqual((d / "secret_b.csv").read_text(encoding="cp949"), SAMPLE)
            self.assertFalse((d / "empty.csv").exists())
            self.assertFalse((d / "result.csv").exists())


if __name__ == "__main__":
    unittest.main()
