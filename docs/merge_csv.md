# merge_csv — 테스트 CSV 합치기

[← README](../README.md)

폴더 안의 `*.csv`를 모두 읽어 **테스트 케이스 1개당 1줄**인 `result.csv` 하나로 합칩니다. 표준 라이브러리만 씁니다.

```bash
python tools/merge_csv.py "D:\test\csv"                  # → D:\test\csv\result.csv
python tools/merge_csv.py "D:\test\csv" reports/합본.csv  # 저장 위치 지정
python tools/merge_csv.py "D:\test\csv" --sum a          # input의 a를 파일마다 더해 적기
python tools/merge_csv.py "D:\test\csv" --sum a --sum output:b   # 여러 개, 다른 섹션은 섹션:신호
python tools/merge_csv.py "D:\test\csv" --empty 없음     # 값이 하나도 없는 칸에 '없음' 넣기
python tools/merge_csv.py "D:\test" --by-folder         # D:\test\A\*.csv → D:\test\A.csv, B → B.csv …
```

## 폴더별로 따로 합치기 (`--by-folder`)

입력 폴더 **바로 아래** 하위 폴더마다 따로 합쳐 `<폴더명>.csv`로 저장합니다. 다른 옵션(`--sum`, `--test-once`)은 그대로 함께 씁니다.

- 저장 위치는 입력 폴더입니다. 출력 자리에 폴더를 주면 그곳에 저장합니다 (`python tools/merge_csv.py "D:\test" reports --by-folder`).
- 입력 폴더 바로 안의 CSV와 두 단계 이상 깊은 폴더는 읽지 않습니다.
- 테스트 CSV가 하나도 없는 폴더는 파일을 만들지 않고 개수만 화면에 나옵니다.
- 저장할 자리에 이 도구의 결과가 아닌 같은 이름의 파일(예: 입력 폴더의 `A.csv`)이 있으면 덮어쓰지 않고 그 폴더를 건너뜁니다. 지난번 결과는 덮어씁니다.

## 입력 형식

| 행 | 내용 |
|---|---|
| 1~2행 | 더미 행 (무시) |
| 3행 | 헤더: `,<input>,a,b,…,<expect>,…,<output>,…,<toutput>,…` — `<섹션>` 뒤의 칸이 그 섹션의 신호 이름 |
| 4행~ | 번호, 테스트명(`<input>` 열), 신호값들 |

쉼표·탭 구분 모두 되고, 인코딩은 UTF-8·CP949를 자동 인식합니다. 빈 행은 건너뜁니다.

## 결과 (`result.csv`)

| test | tc | | input | expect | output | a 합 |
|---|---|---|---|---|---|---|
| 파일명 | 번호 | 테스트명 | 신호 | 신호 | 신호 | 파일별 합계 |

- `--test-once`를 주면 파일명(`test` 칸)을 그 파일의 첫 줄에만 적고, 나머지 줄은 비웁니다. 없으면 줄마다 적습니다.
- 값이 있는 신호만 `신호 : 값`으로, 셀 안에서 줄바꿈해 적습니다.
- 값이 있는 신호가 하나도 없는 input·expect·output 칸은 빈칸입니다. `--empty 값`을 주면 그 값을 넣습니다 (예: `--empty -`, `--empty 없음`). `-`로 시작하는 값은 `--empty=--`처럼 `=`로 붙여 씁니다. 도구 모음 창에서는 '값이 없는 칸에 넣을 값' 칸에 적습니다.
- 한 칸이 엑셀 한도(32,767자)를 넘으면 엑셀이 나머지를 아래 줄들로 밀어내 표가 깨지므로, 넘치는 뒤쪽 신호는 빼고 칸 끝에 `… 엑셀 한 칸에 다 안 들어가 N개 생략`이라고 적습니다. 줄인 칸 수는 화면에 `[생략]`으로 나옵니다. 뺀 신호는 원본 CSV에서 봅니다.
- 넣을 섹션은 스크립트 위쪽 `OUT_SECTIONS`에서 바꿉니다 (예: `["input", "expect", "output", "toutput"]`).
- `--sum 신호`를 주면 맨 오른쪽에 `신호 합` 칸이 생기고, 그 신호를 한 파일의 모든 케이스에 걸쳐 더한 값을 그 파일의 첫 줄에만 적습니다. 섹션을 빼면 input이고, 다른 섹션은 `--sum output:신호`처럼 씁니다. 숫자가 아닌 값은 빼고 더하며, 뺀 개수는 화면에 나옵니다. `--sum`이 없으면 합계 칸도 없습니다.
- 저장할 자리에 이 도구의 결과가 아닌 파일이 이미 있으면 덮어쓰지 않고 건너뜁니다 (입력 데이터 보호).
- 엑셀에서 한글이 보이도록 UTF-8(BOM)로 저장합니다. 필요하면 `OUT_ENCODING = "cp949"`.
- 화면에는 읽은 파일 수·줄 수와 건너뛴 이유별 개수만 나오고, 파일·폴더 이름은 나오지 않습니다. 문서보안(DRM)이 걸린 파일과, 3행에 `<섹션>`이 없는 CSV(같은 폴더의 `vars.csv` 등)는 건너뜁니다.
