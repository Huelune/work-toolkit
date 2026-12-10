"""CT 테스트 파일 두 개(고치기 전, 고친 뒤)가 어디서 어떻게 다른지 보여 준다.

CT에서 설정 하나를 바꾸면 파일의 어느 부분이 바뀌는지 알아내는 데 쓴다.
화면에서는 문자열을 글자 종류만 남기고 가린다. 가리지 않은 내용은 실행한 폴더의 ct_diff_full.txt 에 쓴다.

사용: python ct_diff.py "<전 파일>" "<후 파일>"
"""
import difflib
import os
import sys
import traceback
import warnings

from ct_tests import string_at
from probe import RUNS, mask

FULL_NAME = 'ct_diff_full.txt'
SCREEN_LINES, SCREEN_COLS = 40, 118
MAX_REGIONS = 11  # 한 곳에 3줄씩, 머리말·요약과 합쳐 한 화면에 들어가는 수


def tokens(d):
    """파일을 (원래 바이트, 화면용 글, 전체용 글, 위치)의 줄로 나눈다. 문자열은 한 덩어리, 나머지는 1바이트씩."""
    toks, i = [], 0
    while i < len(d):
        r = string_at(d, i + 1) if d[i] == 0xfc else None
        m = None if r else RUNS[0][1].match(d, i)
        if r:
            end, s = r[1], r[0]
            shown = 'fc(%d)"%%s"' % len(s)
        elif m:
            end, s = m.end(), m.group().decode('utf-8', 'ignore')
            shown = '"%s"'
        else:
            end, s, shown = i + 1, '', '%02x' % d[i] + '%s'
        toks.append((d[i:end], shown % mask(s), shown % s, i))
        i = end
    return toks


def show(toks, col, width):
    """토큰들을 한 줄로. 길면 앞과 뒤만 남긴다."""
    text = ' '.join(t[col] for t in toks)
    if len(text) <= width:
        return text or '(없음)'
    head = width * 2 // 3
    return text[:head] + ' ... ' + text[-(width - head - 5):]


def diff_ops(a, b):
    """달라진 토큰 구간 (i1, i2, j1, j2)들.

    1바이트 토큰은 같은 값이 너무 많아 통째로 맞추면 매우 느리다. 그래서 문자열에서 끊은 큰 덩어리로
    먼저 맞추고, 달라진 덩어리 안에서만 토큰 단위로 다시 맞춘다.
    """
    def chunks(toks):
        starts = [0] + [i for i, t in enumerate(toks) if i and len(t[0]) > 1]
        return list(zip(starts, starts[1:] + [len(toks)]))

    def keys(toks, cs):
        return [b''.join(t[0] for t in toks[s:e]) for s, e in cs]

    ca, cb = chunks(a), chunks(b)
    ops = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
            None, keys(a, ca), keys(b, cb), autojunk=False).get_opcodes():
        if tag == 'equal':
            continue
        x1 = ca[i1][0] if i1 < len(ca) else len(a)
        x2 = ca[i2 - 1][1] if i2 > i1 else x1
        y1 = cb[j1][0] if j1 < len(cb) else len(b)
        y2 = cb[j2 - 1][1] if j2 > j1 else y1
        while x1 < x2 and y1 < y2 and a[x1][0] == b[y1][0]:
            x1, y1 = x1 + 1, y1 + 1
        while x1 < x2 and y1 < y2 and a[x2 - 1][0] == b[y2 - 1][0]:
            x2, y2 = x2 - 1, y2 - 1
        if x1 < x2 and y1 < y2 and (x2 - x1) * (y2 - y1) <= 250000:
            fine = difflib.SequenceMatcher(
                None, [t[0] for t in a[x1:x2]], [t[0] for t in b[y1:y2]], autojunk=False)
            ops += [(x1 + p1, x1 + p2, y1 + q1, y1 + q2)
                    for tag, p1, p2, q1, q2 in fine.get_opcodes() if tag != 'equal']
        elif x1 < x2 or y1 < y2:
            ops.append((x1, x2, y1, y2))  # 너무 크면 한 구간으로 둔다
    return ops


def run(path_a, path_b):
    """화면에 찍을 줄들을 돌려준다."""
    out, full = [], []
    try:
        with open(path_a, 'rb') as f:
            a = tokens(f.read())
        with open(path_b, 'rb') as f:
            b = tokens(f.read())
        size = lambda toks: sum(len(t[0]) for t in toks)
        ops = diff_ops(a, b)
        out.append('전 %d바이트, 후 %d바이트 (차이 %+d). 달라진 곳 %d군데: 전에서 빠진 %d바이트, 후에 생긴 %d바이트' % (
            size(a), size(b), size(b) - size(a), len(ops),
            sum(size(a[i1:i2]) for i1, i2, _, _ in ops), sum(size(b[j1:j2]) for _, _, j1, j2 in ops)))
        out.append('표기: 16진수 = 바이트 하나, fc(글자수)"모양" = 문자열, "모양" = 그 밖의 글자 덩어리')
        for n, (i1, i2, j1, j2) in enumerate(ops):
            head = '#%d 전@%d %d바이트 -> 후@%d %d바이트. 바로 앞: ' % (
                n, a[i1][3] if i1 < len(a) else size(a), size(a[i1:i2]),
                b[j1][3] if j1 < len(b) else size(b), size(b[j1:j2]))
            for col, dest, width in ((1, out if n < MAX_REGIONS else None, SCREEN_COLS), (2, full, 100000)):
                if dest is not None:
                    dest += [head + show(a[max(i1 - 8, 0):i1], col, width - len(head)),
                             '   전: ' + show(a[i1:i2], col, width - 7),
                             '   후: ' + show(b[j1:j2], col, width - 7)]
        if len(ops) > MAX_REGIONS:
            out.append('... 그 밖에 %d군데' % (len(ops) - MAX_REGIONS))
    except Exception as e:
        out.append('오류: 종류=%s. 할 일: 두 경로가 맞는지 확인하고 다시 실행' % type(e).__name__)
        full.append(traceback.format_exc())
    with open(FULL_NAME, 'w', encoding='utf-8') as f:
        f.write('\n'.join(full))
    lines = [ln[:SCREEN_COLS] for ln in out]
    if len(lines) > SCREEN_LINES - 2:
        lines = lines[:SCREEN_LINES - 2] + ['... %d줄 생략' % (len(lines) - (SCREEN_LINES - 2))]
    return lines + ['가리지 않은 전체 내용(이 PC에서만 볼 것): 실행한 폴더의 %s' % FULL_NAME]


def main():
    warnings.simplefilter('ignore')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    if len(sys.argv) != 3:
        print('사용: python ct_diff.py "<전 파일>" "<후 파일>"')
        return
    lines = run(sys.argv[1], sys.argv[2])
    os.system('cls' if os.name == 'nt' else 'clear')  # 고정된 명령만 넘긴다(입력값 없음)
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
