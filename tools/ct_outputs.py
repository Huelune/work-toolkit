"""CT 테스트 파일에서 변수의 output 표시를 보고, 필요한 변수만 남기고 끈다.

사용:
  python ct_outputs.py list "<테스트 파일>" ["<표를 쓸 csv>"]
      변수 목록과 지금 output 을 찍는지를 표로 쓴다(기본: 실행한 폴더의 ct_outputs.csv).
  python ct_outputs.py keep "<테스트 파일>" "<남길 목록>" ["<고친 파일>"]
      목록에 없는 변수의 output 을 끈 사본을 쓴다(기본: 실행한 폴더의 ct_out 폴더에 같은 이름). 원본은 그대로 둔다.
      목록은 한 줄에 이름 하나인 글 파일이나 list 의 표를 고친 csv(첫 칸이 이름).
      표에서는 끌 줄을 지우거나, 그 줄의 output 칸을 '안 찍음'으로 바꾼다.
  python ct_outputs.py look "<테스트 파일>" <위치> [<위치> ...]
      표시 바이트 주변을 보여 준다(구조를 알아낼 때 쓴다).

파일 구조(견본 파일 하나를 보고 추정):
  변수마다 같은 8바이트 모양이 두 번 나오고, 각 모양 바로 뒤 1바이트가 표시다.
  둘째 표시가 output 이고(02 = 찍음, 00 = 안 찍음), 그 바로 뒤(견본에서 10바이트 뒤)에 그 변수의 이름이 온다.
  표시 앞에 있는 이름은 앞 변수의 것이다. 끌 때는 이 1바이트만 바꾸므로 파일 길이는 변하지 않는다.

화면에는 개수만 찍는다. 이름이 든 결과는 실행한 폴더의 파일에만 쓴다(밖으로 보내지 않는다).
"""
import bisect
import collections
import csv
import os
import sys
import traceback
import warnings

from ct_diff import show, tokens
from ct_tests import string_spans

CSV_NAME = 'ct_outputs.csv'
OUT_DIR = 'ct_out'
MISSING_NAME = 'ct_outputs_notfound.txt'
FULL_NAME = 'ct_outputs_full.txt'
SCREEN_LINES, SCREEN_COLS = 40, 118
# shortcut: 견본 파일 하나에서 본 모양이다. 다른 프로젝트의 파일에서 변수가 0개로 나오면 look 으로 다시 확인한다.
SIG = b'\xff\xeb\x03\x06\xfa\xff\xec\x03'
ON, OFF = 2, 0
NAME_GAP = 16  # 표시와 이름 사이가 이보다 멀면 그 표시의 이름으로 보지 않는다(견본에서는 10)


def find_all(d, sig):
    res, i = [], d.find(sig)
    while i >= 0:
        res.append(i + len(sig))
        i = d.find(sig, i + 1)
    return res


def tally(values, fmt, limit=6):
    return ', '.join((fmt + ' %d곳') % kv for kv in collections.Counter(values).most_common(limit)) or '없음'


def scan(d):
    """(변수 기록들, 이름이 뒤따르지 않는 표시의 위치들). 기록은 (이름, output 표시의 위치, 표시에서 이름까지 거리)."""
    spans = string_spans(d)
    starts = [s for _, s, _ in spans]
    recs, loose = [], []
    for f in find_all(d, SIG):
        if f >= len(d):
            continue
        k = bisect.bisect_right(starts, f)
        if k < len(spans) and starts[k] - f - 1 <= NAME_GAP:
            recs.append((spans[k][0], f, starts[k] - f - 1))
        else:
            loose.append(f)
    return recs, loose


def state(d, rec):
    return {ON: '찍음', OFF: '안 찍음'}.get(d[rec[1]], '알 수 없음(값 %02x)' % d[rec[1]])


def do_list(d, csv_path):
    recs, loose = scan(d)
    with open(csv_path or CSV_NAME, 'w', newline='', encoding='utf-8-sig') as f:
        csv.writer(f).writerows([('이름', 'output', '표시 값', '표시에서 이름까지 거리')] + [
            (r[0], state(d, r), '%02x' % d[r[1]], r[2]) for r in recs])
    states = collections.Counter(state(d, r).split('(')[0] for r in recs)
    names = collections.Counter(r[0] for r in recs)
    return ['변수 %d개: output 찍음 %d, 안 찍음 %d, 알 수 없음 %d' % (
                len(recs), states['찍음'], states['안 찍음'], states['알 수 없음']),
            '  이름이 겹치는 변수: %d개' % sum(n for n in names.values() if n > 1),
            '  표시에서 이름까지 거리: ' + tally((r[2] for r in recs), '%d바이트'),
            '  이름이 뒤따르지 않는 표시 %d곳의 값: %s' % (len(loose), tally((d[f] for f in loose), '%02x')),
            '표(이 PC에서만 볼 것): ' + ('지정한 파일' if csv_path else '실행한 폴더의 ' + CSV_NAME)]


def read_names(path):
    with open(path, 'rb') as f:
        raw = f.read()
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = raw.decode('cp949')  # 엑셀이 저장한 csv
    # list 의 표를 그대로 고쳐 쓸 수 있게, 둘째 칸이 '안 찍음'인 줄은 남길 목록에서 뺀다.
    names = set(row[0].strip() for row in csv.reader(text.splitlines())
                if row and row[0].strip() and not (len(row) > 1 and row[1].strip() == '안 찍음'))
    return names - {'이름'}


def do_keep(path, list_path, out_path):
    with open(path, 'rb') as f:
        d = bytearray(f.read())
    keep = read_names(list_path)
    if not keep:
        return ['남길 목록이 비어 있다. 아무것도 하지 않았다. 할 일: 목록 파일에 이름을 한 줄에 하나씩 적는다.']
    out_path = out_path or os.path.join(OUT_DIR, os.path.basename(path))
    if os.path.normcase(os.path.abspath(out_path)) == os.path.normcase(os.path.abspath(path)):
        return ['고친 파일의 위치가 원본과 같다. 아무것도 하지 않았다. 할 일: 다른 위치를 지정한다.']
    recs, loose = scan(d)
    size, kept, off, already, odd = len(d), 0, 0, 0, 0
    for r in recs:
        f = r[1]
        if d[f] not in (ON, OFF):
            odd += 1
        elif d[f] == OFF:
            already += r[0] in keep
        elif r[0] in keep:
            kept += 1
        else:
            d[f] = OFF
            off += 1
    assert len(d) == size
    missing = sorted(keep - set(r[0] for r in recs))
    with open(MISSING_NAME, 'w', encoding='utf-8') as f:
        f.write('\n'.join(missing))
    if os.path.dirname(out_path):
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, 'wb') as f:
        f.write(d)
    return ['변수 %d개 중 output 이 켜져 있던 것 %d개' % (len(recs), kept + off),
            '  남김: %d개' % kept,
            '  끔: %d개' % off,
            '  목록에 있지만 원래 꺼져 있어 그대로 둠(이 도구는 켜지 않는다): %d개' % already,
            '  목록에 있지만 파일에 없는 이름: %d개 (실행한 폴더의 %s)' % (len(missing), MISSING_NAME),
            '  값이 견본과 달라 건드리지 않음: %d개' % odd,
            '  이름이 뒤따르지 않는 표시 중 켜져 있어 그대로 남은 것: %d곳' % sum(d[f] == ON for f in loose),
            '고친 파일: %s. 원본은 그대로이고, 바꾼 것은 %d바이트, 길이는 같다.' % (
                '지정한 파일' if os.path.dirname(out_path) != OUT_DIR else '실행한 폴더의 %s 폴더' % OUT_DIR, off)]


def do_look(d, offsets):
    """(화면 줄들, 전체 줄들)"""
    out, full = [], []
    toks = tokens(d)
    index = {t[3]: n for n, t in enumerate(toks)}
    strs = [n for n, t in enumerate(toks) if len(t[0]) > 1]         # 문자열 토큰의 번호
    ends = [toks[n][3] + len(toks[n][0]) for n in strs]              # 그 문자열이 끝나는 위치
    starts = [toks[n][3] for n in strs]
    n_sig = len(SIG)
    for off in offsets:
        if off not in index or off < n_sig:
            out.append('@%d: 이 위치는 바이트 하나로 읽히지 않는다(문자열 안이거나 파일 밖). 위치를 확인한다.' % off)
            continue
        k = bisect.bisect_right(ends, off)                           # off 앞에서 끝나는 문자열의 수
        out.append('@%d 값 %02x. 앞 %d바이트와 같은 모양이 파일에 나오는 곳: %s' % (off, d[off], n_sig, ', '.join(
            '%d바이트 %d곳' % (n, len(find_all(d, d[off - n:off]))) for n in (8, 6, 4, 3))))
        full.append(out[-1])
        for col, dest, width in ((1, out, SCREEN_COLS), (2, full, 100000)):
            for back in (1, 2, 3):
                if k - back >= 0:
                    dest.append('  앞 %d번째 문자열(%d바이트 앞에서 끝남): %s' % (
                        back, off - ends[k - back], show([toks[strs[k - back]]], col, width - 40)))
            for fwd in (0, 1):
                if k + fwd < len(strs):
                    dest.append('  뒤 %d번째 문자열(%d바이트 뒤에서 시작): %s' % (
                        fwd + 1, starts[k + fwd] - off - 1, show([toks[strs[k + fwd]]], col, width - 40)))
            first = strs[k - 1] if k else 0
            dest.append('  앞 문자열부터 값 뒤 4바이트까지: ' + show(toks[first:index[off] + 5], col, width - 34))
    good = [off for off in offsets if off in index and off >= n_sig]
    if good:
        flags = [f for f in find_all(d, d[good[0] - n_sig:good[0]]) if f < len(d)]
        prev = [bisect.bisect_right(ends, f) for f in flags]
        lines = ['첫 위치와 앞 %d바이트가 같은 곳 %d개를 모두 보면:' % (n_sig, len(flags)),
                 '  그 자리의 값: ' + tally((d[f] for f in flags), '%02x'),
                 '  앞 문자열 끝에서 그 자리까지의 거리: ' + tally((f - ends[k - 1] for f, k in zip(flags, prev) if k), '%d바이트'),
                 '  이웃한 두 곳 사이에 든 문자열 수: ' + tally((b - a for a, b in zip(prev, prev[1:])), '%d개'),
                 '  앞 문자열이 서로 다른 것: %d가지' % len(set(toks[strs[k - 1]][0] for k in prev if k))]
        out += lines
        full += lines
    with open(FULL_NAME, 'w', encoding='utf-8') as f:
        f.write('\n'.join(full))
    return out + ['가리지 않은 내용(이 PC에서만 볼 것): 실행한 폴더의 %s' % FULL_NAME]


USAGE = ['사용: python ct_outputs.py list "<테스트 파일>" ["<표를 쓸 csv>"]',
         '      python ct_outputs.py keep "<테스트 파일>" "<남길 목록>" ["<고친 파일>"]',
         '      python ct_outputs.py look "<테스트 파일>" <위치> [<위치> ...]']


def run(args):
    """화면에 찍을 줄들을 돌려준다."""
    try:
        mode, rest = (args[0] if args else ''), args[1:]
        if mode == 'keep' and len(rest) in (2, 3):
            out = do_keep(rest[0], rest[1], rest[2] if len(rest) == 3 else None)
        elif mode in ('list', 'look') and rest:
            with open(rest[0], 'rb') as f:
                d = f.read()
            if mode == 'list' and len(rest) <= 2:
                out = do_list(d, rest[1] if len(rest) == 2 else None)
            elif mode == 'look' and len(rest) >= 2:
                out = do_look(d, [int(x) for x in rest[1:]])
            else:
                out = USAGE
        else:
            out = USAGE
    except Exception as e:
        with open(FULL_NAME, 'w', encoding='utf-8') as f:
            f.write(traceback.format_exc())
        out = ['오류: 종류=%s. 할 일: 경로가 맞는지, 쓸 파일이 엑셀에 열려 있지 않은지 확인하고 다시 실행' % type(e).__name__,
               '자세한 내용(이 PC에서만 볼 것): 실행한 폴더의 %s' % FULL_NAME]
    lines = [ln[:SCREEN_COLS] for ln in out]
    if len(lines) > SCREEN_LINES:
        lines = lines[:SCREEN_LINES - 2] + ['... %d줄 생략' % (len(lines) - (SCREEN_LINES - 2)), lines[-1]]
    return lines


def main():
    warnings.simplefilter('ignore')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    lines = run(sys.argv[1:])
    os.system('cls' if os.name == 'nt' else 'clear')  # 고정된 명령만 넘긴다(입력값 없음)
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
