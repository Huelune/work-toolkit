import importlib.machinery
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
_loader = importlib.machinery.SourceFileLoader("toolkit", str(ROOT / "toolkit.pyw"))
gui = importlib.util.module_from_spec(importlib.util.spec_from_loader("toolkit", _loader))
_loader.exec_module(gui)

SAMPLE = "x\nx\n,<input>,a,<output>,a\n1,first,1,,0\n"


def fields(script, sub=None):
    return next(t[3] for t in gui.TOOLS if t[1] == script and (sub is None or ("fixed", sub) in t[3]))


class BuildArgsTest(unittest.TestCase):
    def test_merge_csv(self):
        args = gui.build_args("merge_csv.py", fields("merge_csv.py"), ["D:/x ", True, False, " a  output:b "], "T")
        self.assertEqual(args, ["D:/x", "--by-folder", "--sum", "a", "--sum", "output:b"])

    def test_folder_diff_saves_report(self):
        vals = ["A", "B", False, True, "*.o build/", "", ""]
        base = str(gui.REPORTS / "folder_diff_T")
        with mock.patch.object(gui, "HAS_EXCEL", True):
            args = gui.build_args("folder_diff.py", fields("folder_diff.py"), vals, "T")
        self.assertEqual(args, ["A", "B", "-B", "-x", "*.o", "build/", "--summary", "--no-color", "-o", base])
        with mock.patch.object(gui, "HAS_EXCEL", False):          # 엑셀 없이도 HTML은 만든다
            args = gui.build_args("folder_diff.py", fields("folder_diff.py"), vals, "T")
        self.assertEqual(args[-2:], ["--html", base + ".html"])

    def test_ct_outputs_keep(self):
        f = fields("ct_outputs.py", "keep")
        self.assertEqual(gui.build_args("ct_outputs.py", f, ["keep", "a.ct", " b.txt "], "T"), ["keep", "a.ct", "b.txt"])
        with self.assertRaises(ValueError) as e:                  # 남길 목록도 꼭 골라야 한다
            gui.build_args("ct_outputs.py", f, ["keep", "a.ct", ""], "T")
        self.assertIn("남길 목록", str(e.exception))

    def test_required_empty(self):
        with self.assertRaises(ValueError) as e:
            gui.build_args("csv_vars.py", fields("csv_vars.py"), ["  "], "T")
        self.assertIn("CSV 폴더", str(e.exception))

    def test_result_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "a.png"
            self.assertEqual(gui.result_dir("img_text.py", [str(img)]), Path(tmp))
            self.assertEqual(gui.result_dir("img_text.py", [tmp]), Path(tmp))
        self.assertEqual(gui.result_dir("func_diff.py", ["A", "B"]), gui.REPORTS)
        self.assertEqual(gui.result_dir("ct_tests.py", ["A"]), gui.REPORTS)   # 실행한 폴더 = reports/


class OutputTest(unittest.TestCase):
    def test_status(self):
        self.assertEqual(gui.status_of("읽음: 파일 1개\n완료 → result.csv\n", ""), "ok")
        self.assertEqual(gui.status_of("[건너뜀] DRM 암호화 파일: 1개\n", ""), "warn")
        self.assertEqual(gui.status_of("[실패] 너무 큼: 1개\n", ""), "error")
        self.assertEqual(gui.status_of("[읽기 오류]\n", ""), "error")
        self.assertEqual(gui.status_of("", "폴더를 찾을 수 없습니다\n"), "error")   # 도구가 멈추며 남긴 말
        self.assertEqual(gui.status_of("오류: 종류=OSError. 할 일: 경로 확인\n", ""), "error")   # CT 도구의 오류

    def test_unexpected_error_hidden(self):
        err = ('Traceback (most recent call last):\n  File "C:\\secret\\x.py", line 1\n'
               "PermissionError: [Errno 13] C:\\secret\\a.csv\n")
        with tempfile.TemporaryDirectory() as tmp, mock.patch("tempfile.gettempdir", return_value=tmp):
            text = gui.summarize("읽음: 파일 1개\n", err)
            self.assertEqual((Path(tmp) / gui.ERROR_LOG).read_text(encoding="utf-8"), err)
        self.assertIn("읽음: 파일 1개", text)
        self.assertIn("PermissionError", text)
        self.assertNotIn("secret", text)              # 경로가 든 오류 원문은 창에 보이지 않음

    def test_run_ct_tests_in_reports(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(gui, "REPORTS", Path(tmp) / "reports"):
            text = gui.summarize(*gui.run_tool("ct_tests.py", [tmp]))
            self.assertNotIn("\f", text)                      # 도구가 화면을 지우며 남긴 글자는 뺀다
            self.assertTrue((Path(tmp) / "reports" / "ct_tests.csv").exists())

    def test_run_merge_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "case.csv").write_text(SAMPLE, encoding="utf-8")
            args = gui.build_args("merge_csv.py", fields("merge_csv.py"), [tmp, False, False, ""], "T")
            text = gui.summarize(*gui.run_tool("merge_csv.py", args))
            self.assertIn("읽음: 파일 1개, 1줄", text)
            self.assertTrue((Path(tmp) / "result.csv").exists())


class WindowTest(unittest.TestCase):
    def test_window_builds(self):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("화면 없음")
        try:
            gui.build(root)
            root.update()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
