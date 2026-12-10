"""
업무 도구 모음 창. 이 파일을 더블클릭하면 열린다 (명령을 몰라도 됨).

tools/ 안의 도구를 그대로 실행하고, 도구가 찍는 안내 문구를 창 아래에 보여 준다.
도구를 더하려면 TOOLS에 한 항목을 넣는다. 칸 종류:
  dir    꼭 고를 폴더          path   꼭 고를 파일 또는 폴더
  file   고르면 붙는 파일 옵션  check  켜고 끄는 옵션
  words  띄어 쓴 값을 옵션 하나 뒤에 모두 (-x a b)
  repeat 띄어 쓴 값마다 옵션을 하나씩 (--sum a --sum b)
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
REPORT_TOOLS = ("folder_diff.py", "func_diff.py")    # 결과를 reports/에 엑셀·HTML로 남기는 도구
ERROR_LOG = "toolkit_error.txt"                     # %TEMP% 안. 창에는 이 이름만 보인다
HAS_EXCEL = importlib.util.find_spec("openpyxl") is not None   # 도구도 이 창과 같은 Python으로 돈다
NO_EXCEL = "[안내] openpyxl이 없어 엑셀은 빼고 HTML 리포트만 만듦 → 엑셀도 원하면 pip install openpyxl"

DIFF_FIELDS = [
    ("dir", "이전 폴더"), ("dir", "현재 폴더"),
    ("check", "줄 앞뒤 공백 차이 무시", "-w"), ("check", "빈 줄 차이 무시", "-B"),
    ("words", "제외할 패턴", "-x", "띄어 써서 여러 개 (예: *.o build/)"),
    ("words", "비교할 확장자만", "-e", "비우면 전부 (예: .c .h)"),
]
TOOLS = [  # (이름, 스크립트, 설명, 칸들)
    ("바뀐 파일 찾기", "folder_diff.py",
     "두 폴더를 비교해 추가·삭제·변경된 파일을 엑셀(목록)과 HTML(바뀐 내용)로 만듭니다.",
     DIFF_FIELDS + [("file", "비교할 파일 목록", "-l", "선택. 엑셀 A열 또는 한 줄에 하나")]),
    ("바뀐 함수 찾기", "func_diff.py",
     ".c 파일에서 추가·삭제·변경된 함수를 찾아 리뷰 체크리스트 엑셀로 만듭니다.",
     DIFF_FIELDS[:5] + [("words", "비교할 확장자만", "-e", "비우면 .c"),
                        ("file", "리뷰할 함수 목록", "-l", "선택. 엑셀 A열 파일명, B열 함수명")]),
    ("테스트 CSV 합치기", "merge_csv.py",
     "폴더 안의 테스트 CSV를 테스트 케이스 1개당 1줄인 result.csv 하나로 합칩니다.",
     [("dir", "CSV 폴더"),
      ("check", "하위 폴더마다 따로 합치기 (<폴더명>.csv)", "--by-folder"),
      ("check", "파일명을 파일의 첫 줄에만 적기", "--test-once"),
      ("repeat", "합계를 낼 신호", "--sum", "선택. 띄어 써서 여러 개, 다른 섹션은 output:b")]),
    ("CSV에서 쓴 변수 정리", "csv_vars.py",
     "폴더 안의 테스트 CSV에서 한 번이라도 값이 적힌 변수를 vars.csv로 정리합니다.",
     [("dir", "CSV 폴더")]),
    ("이미지 글자를 텍스트로", "img_text.py",
     "이미지 안의 글자를 읽어 같은 폴더에 같은 이름의 .txt로 저장합니다.",
     [("path", "이미지 또는 폴더")]),
]
BROWSE = {"dir": [("찾기…", "dir")], "file": [("찾기…", "file")], "path": [("파일…", "file"), ("폴더…", "dir")]}


def build_args(script, fields, values, stamp):
    """칸 값들 → 도구에 넘길 인자. 꼭 고를 칸이 비었으면 ValueError(안내 문구)"""
    args, opts = [], []
    for (kind, label, *flag), v in zip(fields, values):
        if kind == "check":
            opts += flag[:1] if v else []
            continue
        v = v.strip()
        if kind in ("dir", "path"):
            if not v:
                raise ValueError(f"[입력] {label}: 비어 있음 → 찾기 버튼으로 고르세요")
            args.append(v)
        elif kind == "file" and v:
            opts += [flag[0], v]
        elif kind == "words" and v:
            opts += [flag[0], *v.split()]
        elif kind == "repeat":
            for w in v.split():
                opts += [flag[0], w]
    if script in REPORT_TOOLS:   # 실행 시각을 이름에 넣어 지난 결과나 열어 둔 엑셀과 겹치지 않게
        base = str(REPORTS / f"{Path(script).stem}_{stamp}")
        opts += ["--summary", "--no-color"] + (["-o", base] if HAS_EXCEL else ["--html", base + ".html"])
    return args + opts


def result_dir(script, values):
    """'결과 폴더 열기'로 열 폴더"""
    if script in REPORT_TOOLS:
        return REPORTS
    p = Path(values[0].strip())   # 나머지 도구는 첫 칸이 입력 폴더나 파일이고 결과도 그 곁에 생긴다
    return p if p.is_dir() else p.parent


def run_tool(script, args):
    """도구를 실행해 (출력, 오류 출력)을 돌려준다"""
    exe = Path(sys.executable).with_name("python.exe")   # pythonw로 열렸어도 출력을 받으려면 python.exe
    exe = exe if exe.exists() else Path(sys.executable)
    try:
        r = subprocess.run([str(exe), str(ROOT / "tools" / script), *args], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return "", "[오류] 도구를 실행할 수 없음 → Python 설치를 확인하세요"
    return r.stdout, r.stderr


def summarize(out, err):
    """도구 출력 → 창에 보일 글. 예상 못 한 오류의 원문은 경로가 들어 있을 수 있어 임시 파일로만"""
    if "Traceback" not in err:
        return (out + err).strip()
    (Path(tempfile.gettempdir()) / ERROR_LOG).write_text(err, encoding="utf-8")
    kind = err.strip().splitlines()[-1].split(":")[0]
    return f"{out.strip()}\n[오류] 예상하지 못한 오류 ({kind}) → 자세한 내용은 %TEMP%\\{ERROR_LOG}".strip()


def build(root):
    import tkinter as tk
    from tkinter import filedialog, font, ttk

    root.title("업무 도구 모음")
    root.geometry("900x600")
    for name in ("TkDefaultFont", "TkTextFont"):
        font.nametofont(name).configure(family="맑은 고딕", size=10)
    root.columnconfigure(1, weight=1)
    root.rowconfigure(2, weight=1)

    lb = tk.Listbox(root, exportselection=False, width=22, activestyle="none", font=("맑은 고딕", 11))
    for name, *_ in TOOLS:
        lb.insert("end", name)
    lb.grid(row=0, column=0, rowspan=3, sticky="ns", padx=(10, 0), pady=10)

    box = ttk.Frame(root, padding=(14, 10, 10, 0))
    box.grid(row=0, column=1, sticky="nsew")
    box.columnconfigure(0, weight=1)

    def browse(var, kind):
        p = filedialog.askdirectory() if kind == "dir" else filedialog.askopenfilename()
        if p:
            var.set(str(Path(p)))   # 윈도 모양(\) 경로로

    panels, values = [], []
    for name, script, desc, fields in TOOLS:
        f = ttk.Frame(box)
        f.grid(row=0, column=0, sticky="nsew")
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text=name, font=("맑은 고딕", 13, "bold")).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(f, text=desc, wraplength=600).grid(row=1, column=0, columnspan=4, sticky="w", pady=(2, 10))
        vs, r = [], 1
        for kind, label, *rest in fields:
            r += 1
            if kind == "check":
                v = tk.BooleanVar()
                ttk.Checkbutton(f, text=label, variable=v).grid(row=r, column=0, columnspan=4, sticky="w", pady=2)
            else:
                v = tk.StringVar()
                ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", padx=(0, 10))
                ttk.Entry(f, textvariable=v).grid(row=r, column=1, sticky="ew", pady=3)
                for c, (text, k) in enumerate(BROWSE.get(kind, []), 2):
                    ttk.Button(f, text=text, width=7, command=lambda v=v, k=k: browse(v, k)).grid(
                        row=r, column=c, padx=(4, 0))
                if len(rest) > 1:   # 도움말은 입력 칸 바로 아래
                    r += 1
                    ttk.Label(f, text=rest[1], foreground="gray").grid(row=r, column=1, columnspan=3, sticky="nw")
            vs.append(v)
        panels.append(f)
        values.append(vs)

    bar = ttk.Frame(root, padding=(14, 8, 10, 4))
    bar.grid(row=1, column=1, sticky="ew")
    run_btn = ttk.Button(bar, text="실행")
    open_btn = ttk.Button(bar, text="결과 폴더 열기", state="disabled")
    run_btn.pack(side="left")
    open_btn.pack(side="left", padx=6)

    out = tk.Text(root, height=12, wrap="word", state="disabled", font=("맑은 고딕", 10))
    out.grid(row=2, column=1, sticky="nsew", padx=(14, 0), pady=(0, 10))
    sb = ttk.Scrollbar(root, command=out.yview)
    sb.grid(row=2, column=2, sticky="ns", padx=(0, 10), pady=(0, 10))
    out.configure(yscrollcommand=sb.set)

    def show(text):
        out.configure(state="normal")
        out.delete("1.0", "end")
        out.insert("1.0", text)
        out.configure(state="disabled")

    state = {"tool": 0}
    hint = "왼쪽에서 도구를 고르고, 칸을 채운 뒤 [실행]을 누르세요."

    def select(i):
        state["tool"] = i
        lb.selection_clear(0, "end")
        lb.selection_set(i)
        panels[i].tkraise()
        if run_btn.instate(["!disabled"]):   # 앞 도구의 결과를 지금 도구의 결과로 착각하지 않게
            show(hint)
            open_btn.state(["disabled"])

    def run():
        name, script, _, fields = TOOLS[state["tool"]]
        vals = [v.get() for v in values[state["tool"]]]
        try:
            args = build_args(script, fields, vals, datetime.now().strftime("%Y%m%d_%H%M%S"))
        except ValueError as e:
            show(str(e))
            return
        state["dir"] = result_dir(script, vals)
        run_btn.state(["disabled"])
        open_btn.state(["disabled"])
        show(f"{name} 실행 중…")
        t = threading.Thread(target=lambda: state.update(res=run_tool(script, args)), daemon=True)
        t.start()
        wait(t)

    def wait(t):
        if t.is_alive():   # 창은 한 스레드에서만 만져야 해서, 끝났는지 여기서 들여다본다
            root.after(200, wait, t)
            return
        name, script = TOOLS[state["tool"]][:2]
        note = "" if HAS_EXCEL or script not in REPORT_TOOLS else "\n" + NO_EXCEL
        show(summarize(*state.pop("res")) + note)
        run_btn.state(["!disabled"])
        open_btn.state(["!disabled"])

    def open_result():
        try:
            os.startfile(state["dir"])
        except OSError:
            show("[오류] 결과 폴더가 없음 → 실행 결과의 오류를 먼저 확인하세요")

    run_btn.configure(command=run)
    open_btn.configure(command=open_result)
    lb.bind("<<ListboxSelect>>", lambda e: lb.curselection() and select(lb.curselection()[0]))
    select(0)


def main():
    import tkinter as tk
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)   # 고해상도 화면에서 글자가 흐리지 않게
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    build(root)
    root.mainloop()


if __name__ == "__main__":
    main()
