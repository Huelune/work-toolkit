# csv_vars — 테스트 CSV에서 쓴 변수 정리

[← README](../README.md)

폴더 안의 `*.csv`를 모두 읽어, 실제로 쓴 변수(신호)를 **변수 1개당 1줄**인 `vars.csv`로 정리합니다. 표준 라이브러리만 씁니다.

```bash
python tools/csv_vars.py "D:\test\csv"                  # → D:\test\csv\vars.csv
python tools/csv_vars.py "D:\test\csv" reports/변수.csv  # 저장 위치 지정
```

입력 형식은 [merge_csv](merge_csv.md#입력-형식)와 같습니다.

## 결과 (`vars.csv`)

| 섹션 | 변수 | 사용 파일 수 | 사용 케이스 수 |
|---|---|---|---|
| input | 변수1 | 12 | 87 |
| expect | 변수1 | 12 | 60 |

- 케이스 중 한 번이라도 값이 적힌 변수만 넣습니다. 헤더에만 있고 값이 없는 변수는 빠집니다.
- 같은 이름이라도 섹션이 다르면 다른 줄입니다.
- 섹션은 input, expect, output, 그 밖의 섹션 순서이고, 섹션 안에서는 CSV에 처음 나온 순서입니다.
- 화면에는 읽은 파일 수·변수 수와 건너뛴 이유별 개수만 나옵니다. 문서보안(DRM)이 걸린 파일은 건너뜁니다.
- 3행에 `<섹션>`이 없는 CSV(같은 폴더의 `result.csv` 등)는 테스트 CSV가 아닌 것으로 보고 건너뜁니다.
