# work-toolkit

업무에 쓰는 파이썬 도구 모음입니다. 명령 한 줄로 씁니다.

## 준비 (한 번만)

Python 3.8 이상이 필요합니다. 엑셀 리포트를 쓰려면 한 번 설치합니다.

```bash
pip install -r requirements.txt
```

명령은 모두 이 폴더에서 실행합니다. 경로에 공백이 있으면 따옴표로 감쌉니다.

## 창으로 쓰기 (명령을 몰라도 됨)

`toolkit.pyw`를 더블클릭하면 도구 모음 창이 열립니다. 왼쪽에서 도구를 고르고, [찾기…]로 폴더를 고른 뒤 [실행]을 누릅니다. 결과는 창 아래에 나오고, [결과 폴더 열기]를 누르면 만든 파일이 있는 폴더가 열립니다.

- 비교 도구(바뀐 파일·함수 찾기)의 리포트는 `reports/`에 실행 시각을 붙인 이름(예: `folder_diff_20261210_153000`)으로 저장됩니다. openpyxl이 없으면 엑셀은 빼고 HTML만 만듭니다.
- 더블클릭해도 창이 안 뜨면 [문제 해결](docs/troubleshooting.md)을 봅니다.

## 쓰는 법

### 바뀐 파일 찾기 — folder_diff

```bash
python tools/folder_diff.py 이전폴더 현재폴더 -o reports/결과
```

추가·삭제·변경된 파일을 `reports/결과.xlsx`(목록)와 `reports/결과.html`(바뀐 내용)로 만듭니다.
→ [자세히](docs/folder_diff.md)

### 바뀐 함수 찾기 — func_diff

```bash
python tools/func_diff.py 이전폴더 현재폴더 -o reports/결과
```

`.c` 파일에서 추가·삭제·변경된 함수를 찾습니다. 엑셀이 그대로 리뷰 체크리스트가 됩니다.
리뷰할 함수만 고르려면 `-l 목록.xlsx` (A열 파일명, B열 함수명).
→ [자세히](docs/func_diff.md)

### 테스트 CSV 합치기 — merge_csv

```bash
python tools/merge_csv.py CSV폴더
python tools/merge_csv.py CSV폴더 --sum 신호    # 신호의 파일별 합계 칸 추가
python tools/merge_csv.py CSV폴더 --test-once   # 파일명을 파일의 첫 줄에만 적기
python tools/merge_csv.py CSV폴더 --empty -     # 값이 하나도 없는 칸에 - 넣기
python tools/merge_csv.py CSV폴더 --utest utest폴더   # 파일명 대신 .utest의 테스트 이름 적기
python tools/merge_csv.py CSV폴더 --utest utest폴더 --sort-name   # 테스트 이름 순으로 정렬까지
python tools/merge_csv.py 상위폴더 --by-folder  # 하위 폴더마다 따로 합쳐 <폴더명>.csv로
```

폴더 안의 CSV를 테스트 케이스 1개당 1줄인 `result.csv` 하나로 합칩니다. 줄마다 input·expect·output 신호가 한 칸씩 들어갑니다.
→ [자세히](docs/merge_csv.md)

### 테스트 CSV에서 쓴 변수 정리 — csv_vars

```bash
python tools/csv_vars.py CSV폴더
```

폴더 안의 CSV에서 한 번이라도 값이 적힌 변수를 모아 `vars.csv`로 정리합니다 (섹션, 변수, 사용 파일 수, 사용 케이스 수).
→ [자세히](docs/csv_vars.md)

### 이미지 글자를 텍스트로 — img_text

```bash
python tools/img_text.py 이미지또는폴더
```

이미지 안의 글자를 읽어 같은 이름의 `.txt`로 저장합니다 (`화면.png` → `화면.txt`). 설치할 것이 없습니다.
→ [자세히](docs/img_text.md)

### CT 테스트 파일 다루기 — ct_tests, ct_outputs, ct_diff, probe

```cmd
python tools\ct_tests.py 테스트파일폴더                         # 파일명 → 테스트 이름 표
python tools\ct_outputs.py keep 테스트파일 남길목록.txt          # 목록에 없는 변수의 output 끄기
```

Controller Tester의 테스트 파일에서 테스트 이름 표를 만들고, 필요한 변수만 output으로 남깁니다. 결과는 명령을 실행한 폴더에 생깁니다.
→ [자세히](docs/ct_tools.md)

## 안 될 때

[문제 해결](docs/troubleshooting.md)을 봅니다. folder_diff·func_diff의 옵션은 `-h`로도 볼 수 있습니다.
