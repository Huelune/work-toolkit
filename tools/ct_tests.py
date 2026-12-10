"""CT 테스트 파일에서 테스트 이름을 뽑아 '파일명 -> 테스트 이름' 표를 만든다.

화면에는 개수만 찍는다. 표는 실행한 폴더의 ct_tests.csv 또는 지정한 파일에 쓴다(밖으로 보내지 않는다).

사용: python ct_tests.py "<테스트 파일들이 든 폴더>" ["<표를 쓸 csv 파일>"]

파일 형식(견본 파일 하나를 보고 추정):
  00 01, 1바이트 길이, 클래스 이름, ... 그 뒤로 문자열마다 fc, 길이, 글자들.
  파일명(확장자 제외)과 같은 문자열이 하나 있고, 거기서 세 번째 뒤 문자열이 테스트 이름이다.
"""
import collections
import csv
import os
import sys
import traceback
import warnings

OUT_NAME = 'ct_tests.csv'
LOG_NAME = 'ct_tests_error.txt'
NAME_AFTER_STEM = 3   # 파일명 문자열에서 테스트 이름까지의 거리
NAME_INDEX = 7        # 파일명 문자열이 없을 때 쓰는 순서(0부터). 이때는 '확인 필요'로 표시한다.
MAX_BYTES = 50 << 20


def is_ct(d):
    name = d[3:3 + d[2]] if len(d) > 3 else b''
    return d[:2] == b'\x00\x01' and b'.' in name and max(name) < 128 and len(name) == d[2]


def string_at(d, i):
    """i 위치의 길이 + 글자들. (문자열, 다음 위치) 또는 None."""
    if i >= len(d):
        return None
    length = d[i]
    i += 1
    if length == 0x80:
        # shortcut: 127자를 넘는 길이와 255 이상 글자(한글 등)의 바이트 순서는 견본에 없어 낮은 바이트 먼저로
        # 가정했다. 그런 이름이 깨져 나오면 여기 두 곳의 순서를 바꾼다.
        if i + 2 > len(d):
            return None
        length = d[i] | d[i + 1] << 8
        i += 2
    elif length > 127:
        return None
    chars = []
    for _ in range(length):
        if i >= len(d):
            return None
        c = d[i]
        i += 1
        if c == 0xff:
            if i + 2 > len(d):
                return None
            c = d[i] | d[i + 1] << 8
            i += 2
        chars.append(chr(c))
    s = ''.join(chars)
    return (s, i) if s and s.isprintable() else None


def string_spans(d):
    """파일 안의 문자열들: (문자열, 시작 위치, 끝 위치)"""
    res, i = [], d.find(b'\xfc')
    while i >= 0:
        r = string_at(d, i + 1)
        if r:
            res.append((r[0], i, r[1]))
        i = d.find(b'\xfc', r[1] if r else i + 1)
    return res


def strings(d):
    return [s for s, _, _ in string_spans(d)]


def test_name(d, stem):
    """(테스트 이름, 상태, 파일명 문자열의 순서, 사이 문자열의 길이). 상태가 비어 있으면 정상."""
    ss = strings(d)
    if stem in ss:
        a = ss.index(stem)
        if a + NAME_AFTER_STEM < len(ss):
            return ss[a + NAME_AFTER_STEM], '', a, len(ss[a + NAME_AFTER_STEM - 1])
        return '', '확인 필요: 문자열 부족', a, None
    if len(ss) > NAME_INDEX:
        return ss[NAME_INDEX], '확인 필요: 파일명 문자열 없음, 순서로 추정', None, None
    return '', '확인 필요: 문자열 부족', None, None


def tally(counter, unit):
    return ', '.join('%s%s %d개' % (k, unit, n) for k, n in counter.most_common(5)) or '없음'


def run(target, out_path=None):
    """화면에 찍을 줄들을 돌려준다. 표는 out_path(없으면 실행한 폴더의 ct_tests.csv)에 쓴다."""
    try:
        if os.path.isdir(target):
            files = sorted(os.path.join(dp, fn) for dp, _, fns in os.walk(target) for fn in fns)
        else:
            files = [target]
            target = os.path.dirname(target)
            os.stat(files[0])
        rows, other, unread = [], 0, 0
        status, anchors, gaps = collections.Counter(), collections.Counter(), collections.Counter()
        for p in files:
            try:
                if os.path.getsize(p) > MAX_BYTES:
                    raise OSError
                with open(p, 'rb') as f:
                    d = f.read()
            except OSError:
                unread += 1
                continue
            if not is_ct(d):
                other += 1
                continue
            name, st, anchor, gap = test_name(d, os.path.splitext(os.path.basename(p))[0])
            rows.append((os.path.relpath(p, target or '.'), name, st))
            status[st] += 1
            if anchor is not None:
                anchors[anchor + 1] += 1
            if gap is not None:
                gaps[gap] += 1
        with open(out_path or OUT_NAME, 'w', newline='', encoding='utf-8-sig') as f:
            csv.writer(f).writerows([('파일', '테스트 이름', '상태')] + rows)
        names = [r[1] for r in rows if r[1]]
        lens = sorted(len(n) for n in names)
        lines = ['CT 테스트 파일 %d개 (형식이 다른 파일 %d개는 건너뜀, 읽지 못함·너무 큼 %d개)' % (len(rows), other, unread),
                 '  테스트 이름을 뽑음: %d개' % status.pop('', 0)]
        lines += ['  %s: %d개' % kv for kv in status.most_common()]
        lines += ['  파일명 문자열의 순서: ' + tally(anchors, '번째'),
                  '  파일명과 테스트 이름 사이 문자열의 길이: ' + tally(gaps, '자'),
                  '  테스트 이름: 서로 다른 이름 %d개%s' % (
                      len(set(names)), ', 길이 %d~%d자' % (lens[0], lens[-1]) if lens else ''),
                  '  파일명과 테스트 이름이 같은 파일: %d개' % sum(
                      os.path.splitext(os.path.basename(r[0]))[0] == r[1] for r in rows),
                  '표(이 PC에서만 볼 것): ' + ('지정한 파일' if out_path else '실행한 폴더의 ' + OUT_NAME)]
        return lines
    except Exception as e:
        with open(LOG_NAME, 'w', encoding='utf-8') as f:
            f.write(traceback.format_exc())
        return ['오류: 종류=%s. 할 일: 경로가 맞는지, 표를 쓸 폴더가 있는지, 표 파일이 엑셀에 열려 있지 않은지 확인하고 다시 실행' % type(e).__name__,
                '자세한 내용(이 PC에서만 볼 것): 실행한 폴더의 %s' % LOG_NAME]


def main():
    warnings.simplefilter('ignore')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    if len(sys.argv) not in (2, 3):
        print('사용: python ct_tests.py "<테스트 파일들이 든 폴더>" ["<표를 쓸 csv 파일>"]')
        return
    lines = run(*sys.argv[1:])
    os.system('cls' if os.name == 'nt' else 'clear')  # 고정된 명령만 넘긴다(입력값 없음)
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
