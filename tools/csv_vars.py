"""
폴더 안의 테스트 CSV들에서 실제로 쓴 변수(신호)를 모아 vars.csv로 정리하는 스크립트.

입력 형식은 merge_csv.py와 같다. 케이스 중 한 번이라도 값이 적힌 변수만 '사용'으로 본다.

출력 (vars.csv) - 변수 1개당 1줄, 같은 이름이라도 섹션이 다르면 다른 줄
  섹션, 변수, 사용 파일 수, 사용 케이스 수

사용법:
  python csv_vars.py <입력폴더> [출력파일]
"""
import argparse
import csv
from collections import Counter
from pathlib import Path

import merge_csv as mc

OUT_HEADER = ["섹션", "변수", "사용 파일 수", "사용 케이스 수"]


def used_vars(path: Path):
    """→ {(섹션, 변수): 값이 있는 케이스 수}. 값이 한 번도 없는 변수는 빠진다."""
    rows = mc.read_rows(path)
    if not rows:
        return Counter()
    colmap, _ = mc.map_sections(rows[mc.HEADER_ROW])
    used = Counter()
    for row in rows[mc.HEADER_ROW + 1:]:
        # dict로 모아 같은 변수가 여러 열에 있어도 케이스당 한 번만, 열 순서대로 센다
        used.update(dict.fromkeys((key for i, key in colmap.items() if i < len(row) and row[i].strip()), 1))
    return used


def main():
    ap = argparse.ArgumentParser(description="폴더 안의 테스트 CSV에서 쓴 변수를 vars.csv로 정리합니다.")
    ap.add_argument("in_dir", nargs="?", default=".", type=Path, help="CSV 폴더")
    ap.add_argument("out", nargs="?", type=Path, help="출력 파일 (기본: 입력폴더/vars.csv)")
    args = ap.parse_args()
    out_path = args.out or args.in_dir / "vars.csv"

    # 화면에는 개수와 이유만 찍는다 (파일·변수 이름은 찍지 않음)
    files, cases, read, skipped = Counter(), Counter(), 0, Counter()
    for path in sorted(args.in_dir.glob("*.csv")):
        if path.resolve() == out_path.resolve():
            continue
        try:
            used = used_vars(path)
        except ValueError as e:
            skipped[str(e)] += 1
            continue
        cases.update(used)
        files.update(used.keys())
        read += 1

    def section_rank(key):            # input, expect, output 먼저, 나머지 섹션은 그 뒤
        sec = key[0]
        return mc.OUT_SECTIONS.index(sec) if sec in mc.OUT_SECTIONS else len(mc.OUT_SECTIONS)

    with out_path.open("w", newline="", encoding=mc.OUT_ENCODING) as f:
        w = csv.writer(f)
        w.writerow(OUT_HEADER)
        # sorted는 순서를 지키므로 섹션 안에서는 처음 나온 순서가 남는다
        w.writerows([sec, sig, files[sec, sig], cases[sec, sig]] for sec, sig in sorted(cases, key=section_rank))
    print(f"읽음: 파일 {read}개, 변수 {len(cases)}개")
    for reason, n in skipped.items():
        print(f"[건너뜀] {reason}: {n}개")
    print(f"완료 → {out_path.name}")


if __name__ == "__main__":
    main()
