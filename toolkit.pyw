"""
업무 도구 모음 창. 이 파일을 더블클릭하면 열린다 (명령을 몰라도 됨).

tools/ 안의 도구를 그대로 실행하고, 도구가 찍는 안내 문구를 창 아래에 보여 준다.
도구를 더하려면 TOOLS에 한 항목을 넣는다. 칸 종류:
  dir    꼭 고를 폴더          path   꼭 고를 파일 또는 폴더    infile 꼭 고를 파일
  file   고르면 붙는 파일 옵션  folder 고르면 붙는 폴더 옵션
  check  켜고 끄는 옵션           fixed  늘 붙는 하위 명령 (칸 없음)
  outputs 바로 앞 칸(CT 테스트 파일)의 변수를 체크해 고르는 목록 → 임시 목록 파일로 넘긴다
  words  띄어 쓴 값을 옵션 하나 뒤에 모두 (-x a b)
  repeat 띄어 쓴 값마다 옵션을 하나씩 (--sum a --sum b)
"""
import csv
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
CWD_TOOLS = ("ct_tests.py", "ct_outputs.py")         # 결과를 실행한 폴더에 쓰는 도구 → reports/에서 실행
REQUIRED = ("dir", "path", "infile")                # 꼭 채워야 하는 칸
ERROR_LOG = "toolkit_error.txt"                     # %TEMP% 안. 창에는 이 이름만 보인다
KEEP_LIST = "toolkit_keep.txt"                      # %TEMP% 안. 창에서 고른 남길 변수 (실제 이름이 들어 있다)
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
      ("folder", ".utest 폴더", "--utest", "선택. 파일명이 같은 .utest의 테스트 이름을 파일명 대신 적음"),
      ("check", "테스트 이름 순으로 정렬 (.utest 폴더 필요)", "--sort-name"),
      ("check", "하위 폴더마다 따로 합치기 (<폴더명>.csv)", "--by-folder"),
      ("check", "파일명을 파일의 첫 줄에만 적기", "--test-once"),
      ("repeat", "합계를 낼 신호", "--sum", "선택. 띄어 써서 여러 개, 다른 섹션은 output:b"),
      ("text", "값이 없는 칸에 넣을 값", "--empty", "선택. 비우면 빈칸 그대로 (예: - 또는 없음)")]),
    ("CSV에서 쓴 변수 정리", "csv_vars.py",
     "폴더 안의 테스트 CSV에서 한 번이라도 값이 적힌 변수를 vars.csv로 정리합니다.",
     [("dir", "CSV 폴더")]),
    ("이미지 글자를 텍스트로", "img_text.py",
     "이미지 안의 글자를 읽어 같은 폴더에 같은 이름의 .txt로 저장합니다.",
     [("path", "이미지 또는 폴더")]),
    ("CT 테스트 이름 표", "ct_tests.py",
     "CT 테스트 파일들이 든 폴더를 훑어 파일·테스트 이름·상태 표(ct_tests.csv)를 만듭니다.",
     [("dir", "테스트 파일 폴더")]),
    ("CT output 남기기", "ct_outputs.py",
     "남길 변수를 체크하거나 목록 파일을 가져온 뒤 실행하면, 나머지 output을 끈 사본을 ct_out 폴더에 만듭니다. "
     "원본은 그대로 둡니다.",
     [("fixed", "keep"), ("infile", "테스트 파일"), ("outputs", "남길 변수")]),
]
BROWSE = {"dir": [("찾기…", "dir")], "folder": [("찾기…", "dir")], "file": [("찾기…", "file")], "infile": [("찾기…", "file")],
          "path": [("파일…", "file"), ("폴더…", "dir")]}


def _ct_outputs():
    """tools/ct_outputs (창에서 변수 목록을 읽을 때 쓴다)"""
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    import ct_outputs
    return ct_outputs


def load_outputs(path):
    """CT 테스트 파일 → [(변수 이름, '찍음'·'안 찍음'·'알 수 없음(…)')].
    처음 나온 순서이고, 같은 이름은 한 줄로 (남기기가 이름 단위라서). 하나라도 찍으면 '찍음'"""
    co = _ct_outputs()
    d = Path(path).read_bytes()
    found = {}
    for rec in co.scan(d)[0]:
        st = co.state(d, rec)
        if rec[0] not in found or st == "찍음":   # 값을 바꿔도 순서는 처음 나온 자리 그대로
            found[rec[0]] = st
    return list(found.items())


def pick_from_list(list_path, items):
    """남길 목록 파일 → (체크할 이름들, 찾은 수, 꺼져 있어 못 남기는 수, 파일에 없는 수)"""
    want = _ct_outputs().read_names(list_path)
    on = {n for n, st in items if st == "찍음"}
    every = {n for n, _ in items}
    return want & on, len(want & on), len(want & (every - on)), len(want - every)


def build_args(script, fields, values, stamp):
    """칸 값들 → 도구에 넘길 인자. 꼭 고를 칸이 비었으면 ValueError(안내 문구)"""
    args, opts = [], []
    for (kind, label, *flag), v in zip(fields, values):
        if kind == "check":
            opts += flag[:1] if v else []
            continue
        if kind == "outputs":    # 고른 이름들을 임시 목록 파일로 넘긴다
            if not v:
                raise ValueError(f"[입력] {label}: 하나도 고르지 않음 → 목록에서 체크하거나 목록 파일을 가져오세요")
            keep = Path(tempfile.gettempdir()) / KEEP_LIST
            with keep.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows([n] for n in v)   # csv로 써야 쉼표가 든 이름도 그대로 읽힌다
            args.append(str(keep))
            continue
        v = v.strip()
        if kind == "fixed":
            args.append(label)
        elif kind in REQUIRED:
            if not v:
                raise ValueError(f"[입력] {label}: 비어 있음 → 찾기 버튼으로 고르세요")
            args.append(v)
        elif kind in ("file", "folder") and v:
            opts += [flag[0], v]
        elif kind == "text" and v:
            opts.append(f"{flag[0]}={v}")   # = 꼴이라야 '-'로 시작하는 값도 옵션으로 안 읽힌다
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
    if script in REPORT_TOOLS + CWD_TOOLS:
        return REPORTS
    p = Path(values[0].strip())   # 나머지 도구는 첫 칸이 입력 폴더나 파일이고 결과도 그 곁에 생긴다
    return p if p.is_dir() else p.parent


def run_tool(script, args):
    """도구를 실행해 (출력, 오류 출력)을 돌려준다"""
    exe = Path(sys.executable).with_name("python.exe")   # pythonw로 열렸어도 출력을 받으려면 python.exe
    exe = exe if exe.exists() else Path(sys.executable)
    cwd = ROOT
    if script in CWD_TOOLS:
        cwd = REPORTS
        REPORTS.mkdir(parents=True, exist_ok=True)
    try:
        r = subprocess.run([str(exe), str(ROOT / "tools" / script), *args], cwd=cwd,
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return "", "[오류] 도구를 실행할 수 없음 → Python 설치를 확인하세요"
    return r.stdout, r.stderr


def summarize(out, err):
    """도구 출력 → 창에 보일 글. 예상 못 한 오류의 원문은 경로가 들어 있을 수 있어 임시 파일로만"""
    out = out.replace("\f", "")      # CT 도구는 찍기 전에 cls로 화면을 지우는데, 출력을 받으면 이 글자만 남는다
    if "Traceback" not in err:
        return (out + err).strip()
    (Path(tempfile.gettempdir()) / ERROR_LOG).write_text(err, encoding="utf-8")
    kind = err.strip().splitlines()[-1].split(":")[0]
    return f"{out.strip()}\n[오류] 예상하지 못한 오류 ({kind}) → 자세한 내용은 %TEMP%\\{ERROR_LOG}".strip()


# 색: 업무용이라 절제한다. 파랑은 실행 버튼·선택·포커스에만 쓴다
FONT = "맑은 고딕"
INK, BODY, SUB, MUTED = "#101828", "#344054", "#475467", "#667085"
SURFACE, LINE, LOG_BG, LOG_LINE = "#FFFFFF", "#D0D5DD", "#F7F8FA", "#EAECF0"
SIDE, SIDE_HOVER, SIDE_SEL, SIDE_TEXT = "#1E2533", "#283142", "#36425C", "#C5CCD8"
ACCENT, ACCENT_HOVER, ACCENT_DOWN, ACCENT_OFF = "#2563EB", "#1D4ED8", "#1E40AF", "#A9C1F5"
STATUS = {  # 상태: (색, 제목)
    "run": (SUB, "실행 중…"), "ok": ("#067647", "완료"), "warn": ("#B54708", "완료 · 확인할 것이 있음"),
    "error": ("#B42318", "실패"), "input": ("#B54708", "입력 확인"),
}
HINT = "칸을 채우고 [실행]을 누르면 결과가 여기에 나옵니다."


def status_of(out, err):
    """도구 출력 → 'ok' / 'warn'(건너뛴 것 있음) / 'error'"""
    if err.strip() or "오류]" in out or "[실패]" in out or out.lstrip("\f").startswith("오류:"):  # 끝은 CT 도구 형식
        return "error"
    return "warn" if any(t in out for t in ("[건너뜀]", "[합계 제외]", "[생략]", "[이름 없음]")) else "ok"


def build(root):
    import tkinter as tk
    from tkinter import filedialog, font, ttk

    scale = root.winfo_fpixels("1i") / 96   # 화면 배율(100%면 1). 픽셀 여백도 배율에 맞춘다

    def px(n):
        return round(n * scale)

    root.title("업무 도구 모음")
    root.geometry(f"{px(980)}x{min(px(700), root.winfo_screenheight() - px(80))}")
    root.minsize(px(820), px(520))
    root.configure(bg=SURFACE)
    icon = tk.PhotoImage(width=32, height=32)   # tk 기본 깃털 아이콘 대신
    icon.put(ACCENT, to=(0, 0, 32, 32))
    for y in (9, 15, 21):
        icon.put("#FFFFFF", to=(8, y, 24, y + 3))
    root.iconphoto(True, icon)
    root.icon = icon                             # 파이썬 쪽 참조가 없으면 그림이 지워진다
    for name in ("TkDefaultFont", "TkTextFont"):
        font.nametofont(name).configure(family=FONT, size=10)

    st = ttk.Style(root)
    st.theme_use("clam")                         # 기본(vista) 테마는 색과 테두리를 바꿀 수 없다

    def flat(pairs):                             # 입체 테두리 없이 한 색으로
        return {"background": pairs, "lightcolor": pairs, "darkcolor": pairs}

    st.configure(".", background=SURFACE, foreground=BODY, font=(FONT, 10), bordercolor=LINE,
                 lightcolor=SURFACE, darkcolor=SURFACE, troughcolor=LOG_BG, focuscolor=ACCENT)
    st.configure("Title.TLabel", foreground=INK, font=(FONT, 15, "bold"))
    st.configure("Desc.TLabel", foreground=SUB)
    st.configure("Help.TLabel", foreground=MUTED, font=(FONT, 9))
    st.configure("Status.TLabel", font=(FONT, 10, "bold"))
    st.configure("TEntry", fieldbackground=SURFACE, padding=(px(8), px(5)), insertcolor=INK)
    st.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)], darkcolor=[("focus", ACCENT)])
    st.configure("TButton", padding=(px(14), px(6)))
    st.map("TButton", foreground=[("disabled", "#98A2B3")], bordercolor=[("focus", ACCENT)],
           **flat([("disabled", SURFACE), ("pressed", "#EAECF0"), ("active", "#F2F4F7")]))
    st.configure("Primary.TButton", foreground="#FFFFFF", bordercolor=ACCENT, font=(FONT, 10, "bold"),
                 padding=(px(30), px(8)), **{k: ACCENT for k in ("background", "lightcolor", "darkcolor")})
    states = [("disabled", ACCENT_OFF), ("pressed", ACCENT_DOWN), ("active", ACCENT_HOVER)]
    st.map("Primary.TButton", foreground=[("disabled", "#FFFFFF")],
           bordercolor=states + [("focus", ACCENT_DOWN)], **flat(states))
    def box(fill, border, mark=False):        # clam은 켜진 칸에 ×를 그려 '꺼짐'처럼 보여서 ✓ 상자를 직접 그린다
        n, gap = px(16), px(9)
        img = tk.PhotoImage(width=n + gap, height=n)   # 오른쪽 gap은 투명 = 글자와의 간격
        img.put(border, to=(0, 0, n, n))
        img.put(fill, to=(1, 1, n - 1, n - 1))
        if mark:
            t = max(2, px(2))
            short = [(n * 0.22 + k, n * 0.48 + k) for k in range(round(n * 0.22))]
            long_ = [(n * 0.44 + k, n * 0.70 - k) for k in range(round(n * 0.36))]
            for x, y in short + long_:
                img.put("#FFFFFF", to=(int(x), int(y), int(x) + t, int(y) + t))
        root.images.append(img)
        return img

    root.images = []
    img_off, img_on, img_dis = box(SURFACE, LINE), box(ACCENT, ACCENT, True), box(LOG_BG, LOG_LINE)
    st.element_create("Box.indicator", "image", img_off, ("selected", img_on), ("active", box("#F2F4F7", MUTED)))
    st.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
        ("Box.indicator", {"side": "left", "sticky": ""}),
        ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [("Checkbutton.label", {"sticky": "nswe"})]}),
    ]})])
    st.configure("TCheckbutton", padding=(0, px(3)))
    st.map("TCheckbutton", background=[("active", SURFACE)])
    st.configure("Warn.TLabel", foreground=STATUS["warn"][0], font=(FONT, 9))
    st.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=BODY, rowheight=px(26),
                 bordercolor=LINE, font=(FONT, 10))
    st.map("Treeview", background=[("selected", "#EAF1FD")], foreground=[("selected", INK)])
    st.configure("Treeview.Heading", background=LOG_BG, foreground=SUB, font=(FONT, 9, "bold"), relief="flat",
                 bordercolor=LOG_LINE, lightcolor=LOG_BG, darkcolor=LOG_BG, padding=(px(6), px(4)))
    st.map("Treeview.Heading", **flat([("active", LOG_LINE)]))
    st.layout("Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [   # 펼치기 표시 자리 없이
        ("Treeitem.image", {"side": "left", "sticky": ""}),
        ("Treeitem.focus", {"side": "left", "sticky": "", "children": [("Treeitem.text", {"side": "left", "sticky": ""})]}),
    ]})])
    st.configure("Vertical.TScrollbar", troughcolor=LOG_BG, bordercolor=LOG_BG, arrowcolor=MUTED,
                 arrowsize=px(12), **{k: "#E4E7EC" for k in ("background", "lightcolor", "darkcolor")})
    st.map("Vertical.TScrollbar", **flat([("active", LINE)]))

    root.columnconfigure(1, weight=1)
    root.rowconfigure(0, weight=1)

    # ---- 왼쪽 메뉴
    side = tk.Frame(root, bg=SIDE, width=px(220))
    side.grid(row=0, column=0, sticky="ns")
    side.pack_propagate(False)
    tk.Label(side, text="업무 도구 모음", bg=SIDE, fg="#FFFFFF", font=(FONT, 12, "bold"), anchor="w").pack(
        fill="x", padx=px(22), pady=(px(24), px(18)))
    items = []
    for name, *_ in TOOLS:
        it = tk.Label(side, text=name, bg=SIDE, fg=SIDE_TEXT, font=(FONT, 10), anchor="w", padx=px(12),
                      pady=px(9), takefocus=1, highlightthickness=1, highlightbackground=SIDE, highlightcolor=ACCENT)
        it.pack(fill="x", padx=px(10), pady=(0, px(2)))
        items.append(it)

    # ---- 오른쪽: 입력 칸 → 실행 버튼 → 상태 → 결과
    main = ttk.Frame(root, padding=(px(36), px(28), px(30), px(24)))
    main.grid(row=0, column=1, sticky="nsew")
    main.columnconfigure(0, weight=1)
    main.rowconfigure(3, weight=1)

    def browse(var, kind):
        p = filedialog.askdirectory() if kind == "dir" else filedialog.askopenfilename()
        if p:
            var.set(str(Path(p)))   # 윈도 모양(\) 경로로

    class Picked:                   # 'outputs' 칸의 값: 체크한 이름들
        def __init__(self):
            self.items, self.checked = [], set()

        def get(self):
            return [n for n, _ in self.items if n in self.checked]

    def picker(f, r, src):
        """src(테스트 파일 칸)의 변수 목록. 줄을 누르거나 스페이스로 체크한다. 차지하는 줄: r ~ r+3"""
        val, job = Picked(), {}
        bar = ttk.Frame(f)
        bar.grid(row=r, column=0, columnspan=4, sticky="ew", pady=(px(16), px(8)))
        holder = ttk.Frame(f)
        holder.grid(row=r + 1, column=0, columnspan=4, sticky="nsew")
        holder.columnconfigure(0, weight=1)
        holder.rowconfigure(0, weight=1)
        f.rowconfigure(r + 1, weight=1)
        tree = ttk.Treeview(holder, columns=("state",), height=6)
        tree.heading("#0", text="변수", anchor="w")
        tree.heading("state", text="지금 output", anchor="w")
        tree.column("#0", minwidth=px(200), stretch=True)
        tree.column("state", width=px(130), stretch=False)
        tree.tag_configure("off", foreground=MUTED)
        tree.grid(row=0, column=0, sticky="nsew")
        tsb = ttk.Scrollbar(holder, command=tree.yview)
        tsb.grid(row=0, column=1, sticky="ns")
        tree.configure(yscrollcommand=tsb.set)
        count = ttk.Label(f, style="Help.TLabel")
        count.grid(row=r + 2, column=0, columnspan=4, sticky="w", pady=(px(6), 0))
        ttk.Label(f, text="실제 변수 이름이 보이는 화면입니다. 캡처해서 밖으로 보내지 마세요.", style="Warn.TLabel").grid(
            row=r + 3, column=0, columnspan=4, sticky="w", pady=(px(2), 0))

        def paint(k):
            n, st_ = val.items[int(k)]
            tree.item(k, image=(img_on if n in val.checked else img_off) if st_ == "찍음" else img_dis)

        def recount(note=""):
            on = sum(st_ == "찍음" for _, st_ in val.items)
            text = f"남길 변수 {len(val.checked)} / 켜진 변수 {on}" if val.items else "테스트 파일을 고르면 변수 목록이 나옵니다."
            count.configure(text=text + (f"   ·   {note}" if note else ""))

        def fill(items, note=""):
            val.items, val.checked = items, {n for n, st_ in items if st_ == "찍음"}
            tree.delete(*tree.get_children())
            for k, (n, st_) in enumerate(items):
                tree.insert("", "end", iid=str(k), text=n, values=(st_,), tags=() if st_ == "찍음" else ("off",))
                paint(str(k))
            recount(note)

        def load():
            job.pop("id", None)
            p = src.get().strip()
            if not (p and Path(p).is_file()):
                fill([])
                return
            try:
                items = load_outputs(p)
            except Exception:       # 어떤 파일을 골라도 창은 계속 써야 하니, 읽다 실패하면 안내만 한다
                fill([], "파일을 읽을 수 없음 → CT 테스트 파일인지 확인")
                return
            fill(items, "" if items else "변수 0개 → CT 테스트 파일인지, output을 추가해 둔 파일인지 확인")

        def changed(*_):            # 경로를 치는 동안 글자마다 읽지 않게 잠깐 기다린다
            if "id" in job:
                f.after_cancel(job["id"])
            job["id"] = f.after(400, load)

        def toggle(keys):
            names = {val.items[int(k)][0] for k in keys if val.items[int(k)][1] == "찍음"}
            if names:
                val.checked = val.checked - names if names <= val.checked else val.checked | names
                for k in keys:
                    paint(k)
                recount()

        def set_all(on):
            val.checked = {n for n, st_ in val.items if st_ == "찍음"} if on else set()
            for k in tree.get_children():
                paint(k)
            recount()

        def take_list():
            if not val.items:
                show("[입력] 테스트 파일: 먼저 고르세요 → 변수 목록이 나온 뒤에 가져올 수 있습니다", "input")
                return
            p = filedialog.askopenfilename(filetypes=[("목록", "*.txt *.csv"), ("모든 파일", "*.*")])
            if not p:
                return
            try:
                keep, found, off, missing = pick_from_list(p, val.items)
            except (OSError, UnicodeDecodeError, csv.Error):
                show("[오류] 목록 파일을 읽을 수 없음 → 한 줄에 이름 하나인 글 파일이나 csv인지 확인", "error")
                return
            val.checked = keep
            for k in tree.get_children():
                paint(k)
            recount(f"가져옴: 찾음 {found} · 꺼져 있어 못 남김 {off} · 없는 이름 {missing}")

        for text, cmd in (("모두 선택", lambda: set_all(True)), ("모두 해제", lambda: set_all(False)),
                          ("목록 파일에서 가져오기…", take_list)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=(0, px(6)))
        tree.bind("<ButtonRelease-1>", lambda e: tree.identify_region(e.x, e.y) in ("tree", "cell")
                  and toggle([tree.identify_row(e.y)]))
        tree.bind("<space>", lambda e: toggle(tree.selection()))
        src.trace_add("write", changed)
        recount()
        return val, tree

    panels, values, inputs, grow = [], [], [], set()
    for name, script, desc, fields in TOOLS:
        f = ttk.Frame(main)
        f.grid(row=0, column=0, sticky="nsew")
        f.grid_remove()             # 자리만 기억해 두고, 고른 도구만 보인다
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text=name, style="Title.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(f, text=desc, style="Desc.TLabel", wraplength=px(640)).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(px(4), px(22)))
        vs, ws, r = [], [], 1
        for kind, label, *rest in fields:
            r += 1
            if kind == "fixed":
                vs.append(tk.StringVar(value=label))
                ws.append(None)
                continue
            if kind == "outputs":
                v, w = picker(f, r, vs[-1])
                grow.add(len(panels))   # 이 도구에서는 결과 칸 대신 목록이 늘어난다
                r += 3
                vs.append(v)
                ws.append(w)
                continue
            if kind == "check":
                v = tk.BooleanVar()
                w = ttk.Checkbutton(f, text=label, variable=v)
                w.grid(row=r, column=0, columnspan=4, sticky="w", pady=px(2))
            else:
                v = tk.StringVar()
                ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", padx=(0, px(18)))
                w = ttk.Entry(f, textvariable=v)
                w.grid(row=r, column=1, sticky="ew", pady=px(4))
                for c, (text, k) in enumerate(BROWSE.get(kind, []), 2):
                    ttk.Button(f, text=text, command=lambda v=v, k=k: browse(v, k)).grid(
                        row=r, column=c, padx=(px(6), 0))
                if len(rest) > 1:   # 도움말은 입력 칸 바로 아래
                    r += 1
                    ttk.Label(f, text=rest[1], style="Help.TLabel").grid(
                        row=r, column=1, columnspan=3, sticky="nw", pady=(0, px(6)))
            vs.append(v)
            ws.append(w)
        panels.append(f)
        values.append(vs)
        inputs.append(ws)

    bar = ttk.Frame(main)
    bar.grid(row=1, column=0, sticky="ew", pady=(px(24), px(22)))
    run_btn = ttk.Button(bar, text="실행", style="Primary.TButton")
    open_btn = ttk.Button(bar, text="결과 폴더 열기", state="disabled")
    run_btn.pack(side="left")
    open_btn.pack(side="left", padx=(px(8), 0))

    stat = ttk.Frame(main)
    stat.grid(row=2, column=0, sticky="ew", pady=(0, px(8)))
    d = px(9)
    dot = tk.Canvas(stat, width=d, height=d, bg=SURFACE, highlightthickness=0)
    dot.create_oval(0, 0, d - 1, d - 1, outline="", fill=SURFACE, tags="dot")
    stat_lbl = ttk.Label(stat, style="Status.TLabel")
    stat_lbl.pack(side="left")

    logf = tk.Frame(main, bg=LOG_BG, highlightthickness=1, highlightbackground=LOG_LINE, highlightcolor=LOG_LINE)
    logf.grid(row=3, column=0, sticky="nsew")
    logf.columnconfigure(0, weight=1)
    logf.rowconfigure(0, weight=1)
    log = tk.Text(logf, height=5, wrap="word", state="disabled", font=(FONT, 10), bg=LOG_BG, fg=BODY,
                  relief="flat", bd=0, highlightthickness=0, padx=px(16), pady=px(12),
                  selectbackground="#C7D7FB", selectforeground=INK, inactiveselectbackground="#DCE5FB")
    log.grid(row=0, column=0, sticky="nsew")
    log.tag_configure("hint", foreground=MUTED)
    sb = ttk.Scrollbar(logf, command=log.yview)
    sb.grid(row=0, column=1, sticky="ns")

    def scrolled(a, b):             # 글이 넘칠 때만 스크롤바를 보인다
        sb.grid() if (float(a), float(b)) != (0.0, 1.0) else sb.grid_remove()
        sb.set(a, b)
    log.configure(yscrollcommand=scrolled)

    def show(text, kind=None):
        log.configure(state="normal")
        log.delete("1.0", "end")
        log.insert("1.0", text, () if kind else ("hint",))
        log.configure(state="disabled")
        color, title = STATUS.get(kind, (INK, "결과"))
        stat_lbl.configure(text=title, foreground=color)
        dot.itemconfigure("dot", fill=color)
        if kind:
            dot.pack(side="left", padx=(0, px(8)), before=stat_lbl)
        else:
            dot.pack_forget()

    state = {"tool": 0}

    def paint(hover=None):
        for i, it in enumerate(items):
            sel = i == state["tool"]
            bg = SIDE_SEL if sel else SIDE_HOVER if i == hover else SIDE
            it.configure(bg=bg, highlightbackground=bg, fg="#FFFFFF" if sel else SIDE_TEXT,
                         font=(FONT, 10, "bold" if sel else "normal"))

    def select(i):
        state["tool"] = i
        for p in panels:
            p.grid_remove()
        panels[i].grid()
        main.rowconfigure(0, weight=1 if i in grow else 0)
        main.rowconfigure(3, weight=0 if i in grow else 1)
        paint()
        if run_btn.instate(["!disabled"]):   # 앞 도구의 결과를 지금 도구의 결과로 착각하지 않게
            show(HINT)
            open_btn.state(["disabled"])

    def step(i):                    # 위·아래 화살표로 메뉴 이동
        i %= len(items)
        select(i)
        items[i].focus_set()

    for i, it in enumerate(items):
        it.bind("<Button-1>", lambda e, i=i: step(i))
        it.bind("<Return>", lambda e, i=i: select(i))
        it.bind("<space>", lambda e, i=i: select(i))
        it.bind("<Down>", lambda e, i=i: step(i + 1))
        it.bind("<Up>", lambda e, i=i: step(i - 1))
        it.bind("<Enter>", lambda e, i=i: paint(hover=i))
        it.bind("<Leave>", lambda e: paint())

    def run():
        name, script, _, fields = TOOLS[state["tool"]]
        vals = [v.get() for v in values[state["tool"]]]
        try:
            args = build_args(script, fields, vals, datetime.now().strftime("%Y%m%d_%H%M%S"))
        except ValueError as e:
            show(str(e), "input")
            empty = [j for j, (kind, *_) in enumerate(fields) if kind in REQUIRED + ("outputs",)
                     and not (vals[j].strip() if isinstance(vals[j], str) else vals[j])]
            inputs[state["tool"]][empty[0]].focus_set()
            return
        state["dir"] = result_dir(script, vals)
        run_btn.state(["disabled"])
        open_btn.state(["disabled"])
        show("잠시 기다려 주세요. 폴더가 크면 몇 분 걸릴 수 있습니다.", "run")
        t = threading.Thread(target=lambda: state.update(res=run_tool(script, args)), daemon=True)
        t.start()
        wait(t)

    def wait(t):
        if t.is_alive():   # 창은 한 스레드에서만 만져야 해서, 끝났는지 여기서 들여다본다
            root.after(200, wait, t)
            return
        out, err = state.pop("res")
        kind = status_of(out, err)
        note = "" if HAS_EXCEL or TOOLS[state["tool"]][1] not in REPORT_TOOLS else "\n" + NO_EXCEL
        show(summarize(out, err) + note, kind)
        run_btn.state(["!disabled"])
        if kind != "error":
            open_btn.state(["!disabled"])

    def open_result():
        try:
            os.startfile(state["dir"])
        except OSError:
            show("[오류] 결과 폴더가 없음 → 실행 결과의 오류를 먼저 확인하세요", "error")

    run_btn.configure(command=run)
    open_btn.configure(command=open_result)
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
