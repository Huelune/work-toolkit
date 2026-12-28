"""
폴더 안의 테스트 CSV들을 읽어 하나의 result.csv로 합치는 스크립트.

입력 (a.csv 형식)
  1~2행 : 'x' 더미 행 → 무시
  3행   : 헤더  ,<input>,a,b,c,d,<expect>,a,x,c,d,<output>,a,x,c,d,<toutput>,...
  4행~  : 번호, 테스트명, 신호값들...

출력 (result.csv) - 테스트 케이스 1개당 1줄
  test,tc,,input,expect,output
  파일명, 번호, 테스트명, input "a : 1\nb : 2", expect "a : 1\n...", output "a : 1\nx : 0\n..."
  (값이 있는 신호만 '신호 : 값' 형태로 셀 안에서 줄바꿈)
  --sum을 주면 맨 오른쪽 칸에 그 신호의 파일별 합계 (그 파일의 첫 줄에만)

사용법:
  python merge_csv.py <입력폴더> [출력파일] [--sum 신호] [--sum 섹션:신호] ...
  --sum a          input 섹션의 a를 파일마다 더함
  --sum output:a   다른 섹션은 '섹션:신호'
  --test-once      파일명(test 칸)을 그 파일의 첫 줄에만 적음
  --empty 값       값이 하나도 없는 input·expect·output 칸에 넣을 값 (기본: 빈칸)
  --utest 폴더     파일명(확장자 제외)이 같은 .utest에서 뽑은 테스트 이름을 test 칸에 적음 (하위 폴더까지 찾음)
  --sort-name      --utest로 찾은 테스트 이름 순으로 파일을 늘어놓음 (이름을 못 찾은 파일은 맨 뒤)
  --by-folder      입력폴더 바로 아래 폴더마다 따로 합쳐 <폴더명>.csv로 저장 (출력파일 자리는 저장 폴더)
"""
import argparse
import codecs
import csv
import io
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

import ct_tests

HEADER_ROW = 2                        # 0부터 셈 → 3번째 줄
OUT_SECTIONS = ["input", "expect", "output"]    # result에 넣을 섹션 순서 (toutput 추가 가능)
OUT_HEADER = ["test", "tc", ""] + OUT_SECTIONS
IN_ENCODINGS = ("utf-8-sig", "cp949")
OUT_ENCODING = "utf-8-sig"            # 엑셀 한글용. 필요하면 "cp949"
DRM_SIGNATURE = b"SCDSA"              # 문서보안(DRM) 암호화 파일 헤더
XL_CELL_MAX = 32767                   # 엑셀 한 칸 최대 글자 수. 넘으면 엑셀이 나머지를 아래 줄들로 밀어낸다


def read_rows(path: Path):
    raw = path.read_bytes()
    if raw.startswith(DRM_SIGNATURE):
        raise ValueError("DRM 암호화 파일 → 보안 해제 후 다시 실행")
    for enc in IN_ENCODINGS:
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("인코딩을 알 수 없음 → UTF-8이나 CP949로 저장 후 다시 실행")
    lines = text.splitlines()
    if len(lines) <= HEADER_ROW:
        return []
    head = lines[HEADER_ROW]
    delim = "\t" if head.count("\t") > head.count(",") else ","
    # 줄로 자른 lines가 아니라 원문을 넘겨야 따옴표 셀 안의 줄바꿈이 남는다
    return list(csv.reader(io.StringIO(text, newline=""), delimiter=delim))


def map_sections(header):
    """헤더 → {열번호: (섹션, 신호명)}, 테스트명이 있는 열 번호"""
    colmap, section, name_col = {}, None, None
    for i, cell in enumerate(header):
        cell = cell.strip()
        if cell.startswith("<") and cell.endswith(">"):
            section = cell[1:-1].lower()
            if name_col is None:
                name_col = i          # 첫 마커(<input>) 열 = 테스트명
        elif cell and section:
            colmap[i] = (section, cell)
    if name_col is None:              # 같은 폴더의 result.csv·vars.csv 같은 다른 CSV를 걸러낸다
        raise ValueError("테스트 CSV 형식이 아님 (3행에 <섹션> 없음)")
    return colmap, name_col


def fit_cell(lines):
    """'신호 : 값' 줄들 → (엑셀 한 칸에 들어가는 글, 잘렸는지). 넘치면 뒤쪽 신호를 빼고 뺀 개수를 끝에 적는다"""
    text = "\n".join(lines)
    if len(text) <= XL_CELL_MAX:
        return text, False
    kept, size = [], 40               # 40 = 끝에 붙일 '… N개 생략' 줄 자리
    for line in lines:
        size += len(line) + 1
        if size > XL_CELL_MAX:
            break
        kept.append(line)
    return "\n".join(kept + [f"… 엑셀 한 칸에 다 안 들어가 {len(lines) - len(kept)}개 생략"]), True


def parse_file(path: Path, sum_signals=(), test_once=False, empty=""):
    """sum_signals: 파일마다 합계를 낼 (섹션, 신호)들, empty: 값이 하나도 없는 칸에 넣을 값
    → (결과 줄들, 합계에서 뺀 숫자 아닌 값의 개수, 엑셀 한 칸을 넘어 줄인 칸 수)"""
    rows = read_rows(path)
    if not rows:
        return [], 0, 0
    colmap, name_col = map_sections(rows[HEADER_ROW])

    out, bad, cut = [], 0, 0
    sums = {key: None for key in sum_signals}    # None = 더한 값이 없음 → 빈칸
    for row in rows[HEADER_ROW + 1:]:
        if not any(c.strip() for c in row):
            continue
        cells = {s: [] for s in OUT_SECTIONS}
        for i, (section, sig) in colmap.items():
            val = row[i].strip().replace("\r\n", "\n") if i < len(row) else ""
            if section in cells and val != "":
                cells[section].append(f"{sig} : {val}")
            if (section, sig) in sums and val != "":
                try:
                    sums[section, sig] = (sums[section, sig] or 0) + Decimal(val)
                except InvalidOperation:
                    bad += 1
        tc = row[0].strip()
        name = row[name_col].strip() if name_col is not None and name_col < len(row) else ""
        fitted = [fit_cell(cells[s]) for s in OUT_SECTIONS]
        cut += sum(was_cut for _, was_cut in fitted)
        out.append([path.stem, tc, name] + [text or empty for text, _ in fitted] + [""] * len(sums))
    if test_once:
        for r in out[1:]:
            r[0] = ""                 # 파일명은 그 파일의 첫 줄에만
    if out:
        out[0][3+ len(OUT_SECTIONS):] = ["" if v is None else str(v) for v in sums.values()]
    return out, bad, cut


def find_utests(folder: Path):
    """→ {파일명(확장자 제외, 소문자): [.utest 경로들]}"""
    found = {}
    for p in folder.rglob("*"):
        if p.suffix.lower() == ".utest" and p.is_file():
            found.setdefault(p.stem.lower(), []).append(p)
    return found


def utest_name(paths):
    """파일명이 같은 .utest들 → (테스트 이름, 이름을 못 쓰는 이유). 둘 중 하나는 빈 글"""
    if not paths:
        return "", "파일명이 같은 .utest 없음"
    if len(paths) > 1:
        return "", "파일명이 같은 .utest가 둘 이상"
    try:
        if paths[0].stat().st_size > ct_tests.MAX_BYTES:
            return "", ".utest가 너무 큼"
        data = paths[0].read_bytes()
    except OSError:
        return "", ".utest를 읽지 못함"
    if not ct_tests.is_ct(data):
        return "", ".utest가 CT 테스트 파일 형식이 아님"
    name, status, *_ = ct_tests.test_name(data, paths[0].stem)
    return ("", ".utest에서 뽑은 이름이 확실하지 않음") if status else (name, "")


def natural_key(text):
    """숫자는 크기로 비교하는 정렬 기준 (T_2가 T_10보다 앞), 대소문자는 가리지 않음"""
    return [int(t) if t.isdecimal() else t for t in re.split(r"(\d+)", text.lower())]


def is_other_file(path: Path):
    """이미 있는데 이 도구의 결과가 아닌 파일 → 덮어쓰면 입력 데이터가 사라진다"""
    return path.exists() and not path.read_bytes().startswith((b"test,tc,", codecs.BOM_UTF8 + b"test,tc,"))


def main():
    ap = argparse.ArgumentParser(description="폴더 안의 테스트 CSV를 result.csv 하나로 합칩니다.")
    ap.add_argument("in_dir", nargs="?", default=".", type=Path, help="CSV 폴더")
    ap.add_argument("out", nargs="?", type=Path,
                    help="출력 파일 (기본: 입력폴더/result.csv). --by-folder면 저장 폴더 (기본: 입력폴더)")
    ap.add_argument("--sum", action="append", default=[], metavar="[섹션:]신호",
                    help="파일마다 합계를 낼 신호. 섹션을 빼면 input. 여러 번 쓸 수 있음")
    ap.add_argument("--test-once", action="store_true", help="파일명(test 칸)을 그 파일의 첫 줄에만 적음")
    ap.add_argument("--empty", default="", metavar="값",
                    help="값이 하나도 없는 input·expect·output 칸에 넣을 값 (기본: 빈칸)")
    ap.add_argument("--utest", type=Path, metavar="폴더",
                    help="파일명이 같은 .utest에서 뽑은 테스트 이름을 test 칸에 적음 (하위 폴더까지 찾음)")
    ap.add_argument("--sort-name", action="store_true",
                    help="--utest로 찾은 테스트 이름 순으로 늘어놓음 (이름을 못 찾은 파일은 맨 뒤)")
    ap.add_argument("--by-folder", action="store_true",
                    help="입력폴더 바로 아래 폴더마다 따로 합쳐 <폴더명>.csv로 저장")
    args = ap.parse_args()
    in_dir = args.in_dir
    if args.utest and not args.utest.is_dir():
        ap.exit(2, "[오류] .utest 폴더를 찾을 수 없음 → 폴더를 다시 고르세요\n")
    if args.sort_name and not args.utest:
        ap.exit(2, "[오류] 테스트 이름 순으로 정렬하려면 .utest 폴더가 필요함 → 폴더를 고르세요\n")
    utests = find_utests(args.utest) if args.utest else {}
    if args.by_folder:
        out_dir = args.out or in_dir
        jobs = [(d, out_dir / f"{d.name}.csv") for d in sorted(in_dir.iterdir()) if d.is_dir()]
    else:
        jobs = [(in_dir, args.out or in_dir / "result.csv")]
    # "a" → ("input", "a"), "output:a" → ("output", "a")
    sum_signals = [(sec.lower() or "input", sig) for sec, _, sig in (s.rpartition(":") for s in args.sum)]

    # 화면에는 개수와 이유만 찍는다 (파일·폴더 이름과 경로는 찍지 않음)
    read, lines, written, skipped, not_number, cut_cells = 0, 0, [], Counter(), 0, 0
    named, unnamed = 0, Counter()
    for folder, out_path in jobs:
        if is_other_file(out_path):
            skipped["저장할 이름의 파일이 결과 파일이 아님 → 옮기거나 이름을 바꾼 뒤 다시 실행"] += 1
            continue
        blocks, n = [], 0                 # blocks: (정렬 기준, 그 파일의 줄들)
        for path in sorted(folder.glob("*.csv")):
            if path.resolve() == out_path.resolve():
                continue
            try:
                rows, bad, cut = parse_file(path, sum_signals, args.test_once, args.empty)
            except ValueError as e:
                skipped[str(e)] += 1
                continue
            name = ""
            if args.utest and rows:
                name, reason = utest_name(utests.get(path.stem.lower()))
                if name:
                    named += 1
                    for r in rows:
                        r[0] = r[0] and name      # --test-once로 비운 칸은 그대로
                else:
                    unnamed[reason] += 1
            blocks.append(((not name, natural_key(name or path.stem)), rows))
            not_number += bad
            cut_cells += cut
            n += 1
        if args.by_folder and not n:
            skipped["테스트 CSV가 없는 폴더"] += 1
            continue
        if args.sort_name:
            blocks.sort(key=lambda b: b[0])
        result = [r for _, rows in blocks for r in rows]
        with out_path.open("w", newline="", encoding=OUT_ENCODING) as f:
            w = csv.writer(f)
            w.writerow(OUT_HEADER + [f"{sig} 합" for _, sig in sum_signals])
            w.writerows(result)
        read += n
        lines += len(result)
        written.append(out_path.name)
    print(f"읽음: 파일 {read}개, {lines}줄")
    for reason, n in skipped.items():
        print(f"[건너뜀] {reason}: {n}개")
    if args.utest:
        print(f"테스트 이름을 적음: 파일 {named}개")
    for reason, n in unnamed.items():
        print(f"[이름 없음] {reason} → 파일명을 그대로 적음: {n}개")
    if not_number:
        print(f"[합계 제외] 숫자가 아닌 값: {not_number}개")
    if cut_cells:
        print(f"[생략] 엑셀 한 칸(32,767자)을 넘어 뒤쪽 신호를 뺀 칸: {cut_cells}칸 → 뺀 신호는 원본 CSV에서 확인")
    if args.by_folder:
        print(f"완료 → 폴더별 csv {len(written)}개")
    elif written:
        print(f"완료 → {written[0]}")


if __name__ == "__main__":
    main()
