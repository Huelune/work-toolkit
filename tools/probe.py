"""CT 테스트 파일의 구조를 파악한다.

화면에는 구조(형식, 개수, 도구의 클래스·태그 이름)만 찍고 값과 파일 이름은 가린다.
가리지 않은 전체 내용은 실행한 폴더의 ct_probe_full.txt 에 쓴다(그 파일은 밖으로 보내지 않는다).

사용: python probe.py "<파일 또는 폴더>"
"""
import collections
import gzip
import io
import json
import math
import os
import re
import struct
import sys
import traceback
import warnings
import xml.etree.ElementTree as ET
import zipfile

# 이 접두사로 시작하는 클래스는 도구·표준 라이브러리의 것이므로 이름을 그대로 보여 준다.
SAFE = ('java.', 'javax.', 'org.eclipse.', 'com.codescroll.', 'com.suresoft')
PRIM = {'B': 'byte', 'C': 'char', 'D': 'double', 'F': 'float', 'I': 'int',
        'J': 'long', 'S': 'short', 'Z': 'boolean'}
MAGIC = [(b'PK\x03\x04', 'zip'), (b'\xac\xed\x00\x05', 'java 직렬화'),
         (b'\xca\xfe\xba\xbe', 'java class'), (b'\x1f\x8b', 'gzip'),
         (b'SQLite format 3', 'sqlite'), (b'%PDF', 'pdf')]
FULL_NAME = 'ct_probe_full.txt'
MAX_BYTES = 50 << 20
SCREEN_LINES, SCREEN_COLS = 40, 118

out, full = [], []


def emit(screen, raw=None):
    out.append(screen)
    full.append(screen if raw is None else raw)


def mask(s):
    """글자 종류만 남긴다. 같은 글자가 3번 넘게 이어지면 a{5} 처럼 줄인다."""
    s = re.sub(r'[A-Z]', 'A', s)
    s = re.sub(r'[a-z]', 'a', s)
    s = re.sub(r'[0-9]', '9', s)
    s = re.sub(r'[^\x00-\x7f]', '가', s)
    return re.sub(r'(.)\1{2,}', lambda m: '%s{%d}' % (m.group(1), len(m.group(0))), s)


def looks_text(chunk, enc):
    t = chunk.decode(enc, 'ignore')
    if not t or len(t.encode(enc, 'ignore')) < len(chunk) * 0.95:
        return False
    return sum(c.isprintable() or c in '\r\n\t' for c in t) > len(t) * 0.95


def kind(d):
    for magic, name in MAGIC:
        if d.startswith(magic):
            return name
    if d[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return 'utf-16 글'
    s = d[:4096].lstrip(b'\xef\xbb\xbf \t\r\n')
    if s[:1] == b'<':
        return 'xml'
    if s[:1] in (b'{', b'['):
        return 'json'
    if not d:
        return '빈 파일'
    for enc in ('utf-8', 'cp949'):
        if looks_text(d[:4096], enc):
            return '글(%s)' % enc
    return '바이너리'


# ---- java 직렬화: 전체를 해석하지 않고 클래스 기술자와 문자열만 훑는다 ----

NAME = re.compile(r'[\w.$\[;/]+$')


def utf(b, i):
    """길이 2바이트 + UTF-8 문자열. (문자열, 다음 위치) 또는 None."""
    if i + 2 > len(b):
        return None
    n = struct.unpack_from('>H', b, i)[0]
    raw = b[i + 2:i + 2 + n]
    if len(raw) < n:
        return None
    try:
        return raw.decode('utf-8'), i + 2 + n
    except UnicodeDecodeError:
        return None


def classdesc_at(b, i):
    r = utf(b, i + 1)
    if not r or not 0 < len(r[0]) < 300 or not NAME.match(r[0]):
        return None
    name, j = r
    if j + 11 > len(b):
        return None
    flags, n = b[j + 8], struct.unpack_from('>H', b, j + 9)[0]
    j += 11
    if not flags & 6 or flags >= 0x20 or n > 300:
        return None
    fields = []
    for _ in range(n):
        t = b[j:j + 1].decode('latin-1')
        r = utf(b, j + 1)
        if not t or t not in 'BCDFIJSZL[' or not r or not NAME.match(r[0]):
            return None
        fname, j = r
        if t in 'L[':
            if b[j:j + 1] == b't':
                r = utf(b, j + 1)
                if not r:
                    return None
                t, j = r
            elif b[j:j + 1] == b'q':
                t, j = '(참조)', j + 5
            else:
                return None
        fields.append((fname, t))
    return name, fields


def scan(b, marker, at):
    res, i = [], b.find(marker)
    while i >= 0:
        r = at(b, i)
        if r:
            res.append(r)
        i = b.find(marker, i + 1)
    return res


def string_at(b, i):
    r = utf(b, i + 1)
    if r and r[0] and all(c.isprintable() or c in '\r\n\t' for c in r[0]):
        return r[0]
    return None


def class_name(n):
    """(안전한 이름인가, 읽기 좋은 이름)"""
    dims = len(n) - len(n.lstrip('['))
    c = n.lstrip('[')
    if dims and c in PRIM:
        return True, PRIM[c] + '[]' * dims
    if c.startswith('L') and c.endswith(';'):
        c = c[1:-1]
    c = c.replace('/', '.')
    return c.startswith(SAFE), c + '[]' * dims


def field_type(t):
    if t in PRIM:
        return PRIM[t]
    if t == '(참조)':
        return '객체(참조)'
    safe, c = class_name(t)
    return c.rsplit('.', 1)[-1] if safe else mask(c)


def java(b, pad):
    descs = scan(b, b'r', classdesc_at)
    strs = scan(b, b't', string_at)
    lens = sorted(len(s) for s in strs)
    emit('%s  클래스 기술자 %d개, 문자열 %d개%s' % (
        pad, len(descs), len(strs),
        ' (길이 최소 %d / 중앙 %d / 최대 %d)' % (lens[0], lens[len(lens) // 2], lens[-1]) if lens else ''))
    seen = set()
    for name, fields in descs:
        if name in seen:
            continue
        seen.add(name)
        safe, shown = class_name(name)
        emit('%s  %s { %s }' % (pad, shown if safe else mask(shown), ', '.join(
            '%s:%s' % (f if safe else mask(f), field_type(t)) for f, t in fields)),
            '%s  %s { %s }' % (pad, shown, ', '.join('%s:%s' % ft for ft in fields)))
    full.extend('%s    문자열: %s' % (pad, s) for s in strs[:500])


# ---- 알 수 없는 바이너리: 글자 덩어리와 그 앞의 길이 표시를 본다 ----

RUNS = [('utf-8', re.compile(rb'(?:[\x20-\x7e]|[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}){4,}')),
        ('utf-16-le', re.compile(rb'(?:[\x20-\x7e]\x00|[\x00-\xff][\xac-\xd7]){4,}')),
        ('utf-16-be', re.compile(rb'(?:\x00[\x20-\x7e]|[\xac-\xd7][\x00-\xff]){4,}'))]


def hx(b):
    """바이트를 16진수로. 글자인 바이트는 종류(A, a, 9)만 보여 준다."""
    return ' '.join(mask(chr(c)).rjust(2) if 0x20 < c < 0x7f else '%02x' % c for c in b)


def prefix(b, i, n, chars, wide):
    """글자 덩어리 바로 앞에 그 길이(바이트 수 또는 글자 수)가 적혀 있는가."""
    for name, fmt in (('u32BE', '>I'), ('u32LE', '<I'), ('u16BE', '>H'), ('u16LE', '<H'), ('u8', 'B')):
        w = struct.calcsize(fmt)
        if i >= w and struct.unpack_from(fmt, b, i - w)[0] in (n, chars):
            return name + ' 길이'
    z = 2 if wide else 1
    return 'NUL 끝' if b[i + n:i + n + z] == b'\x00' * z else '표시 없음'


def binary(b, stem, pad):
    emit('%s  앞 16바이트(글자는 종류만): %s' % (pad, hx(b[:16])),
         '%s  앞 16바이트: %s' % (pad, b[:16].hex()))
    runs, used = [], bytearray(len(b))
    for enc, rx in RUNS:
        for m in rx.finditer(b):
            i, j = m.span()
            if any(used[i:j]):
                continue
            used[i:j] = b'\x01' * (j - i)
            s = m.group().decode(enc, 'ignore')
            runs.append((i, j - i, enc, s, prefix(b, i, j - i, len(s), enc != 'utf-8')))
    runs.sort()
    count = lambda key: ', '.join('%s %d' % kv for kv in collections.Counter(key(r) for r in runs).most_common())
    emit('%s  글자 덩어리(4자 이상) %d개, 전체의 %d%% [%s]' % (
        pad, len(runs), 100 * sum(used) // max(len(b), 1), count(lambda r: r[2])))
    emit('%s  덩어리 앞의 길이 표시: %s' % (pad, count(lambda r: r[4])))
    hits = [n for n, r in enumerate(runs) if stem and len(stem) >= 3 and stem in r[3]]
    emit('%s  번호 @위치  [앞 6바이트]  바이트수 인코딩 길이표시  모양' % pad)
    for n in sorted(set(list(range(min(18, len(runs)))) + hits[:6])):
        i, size, enc, s, pre = runs[n]
        note = ''
        if n in hits:
            note = '  <== 파일명과 같음' if s == stem else '  <== 파일명 포함'
        head = '%s  #%d @%d [%s] %d %s %s  ' % (pad, n, i, hx(b[max(i - 6, 0):i]), size, enc, pre)
        emit(head + mask(s)[:40] + note, head + s + note)
    full.extend('%s  #%d @%d %s' % (pad, n, r[0], r[3]) for n, r in enumerate(runs))


# ---- 그 밖의 형식 ----

def entropy(d):
    c = collections.Counter(d[:1 << 20])
    n = sum(c.values())
    return -sum(v / n * math.log2(v / n) for v in c.values()) if n else 0.0


def xml(data, stem, pad):
    paths = collections.OrderedDict()

    def walk(e, p):
        p = p + '/' + str(e.tag).split('}')[-1]
        rec = paths.setdefault(p, [0, [], False, []])
        rec[0] += 1
        for a, v in e.attrib.items():
            a = '@' + a.split('}')[-1]
            if a not in rec[1]:
                rec[1].append(a)
            if stem and stem in v and a not in rec[3]:
                rec[3].append(a)
        t = (e.text or '').strip()
        if t:
            rec[2] = True
            if stem in t and '글' not in rec[3]:
                rec[3].append('글')
        for c in e:
            walk(c, p)

    # 내 PC의 도구가 만든 파일만 읽고, 다른 PC에 설치 없이 돌려야 하므로 표준 라이브러리를 쓴다.
    walk(ET.fromstring(data), '')
    emit('%s  요소 경로 %d종류' % (pad, len(paths)))
    for p, (n, attrs, text, where) in paths.items():
        emit('%s  %s x%d %s%s%s' % (pad, p, n, ' '.join(attrs), ' +글' if text else '',
                                    '  <== 파일명이 여기 있음: ' + ','.join(where) if where else ''))


def js(data, stem, pad):
    paths = collections.OrderedDict()

    def walk(v, p):
        rec = paths.setdefault(p, [0, set(), False])
        rec[0] += 1
        rec[1].add(type(v).__name__)
        if isinstance(v, dict):
            for k, c in v.items():
                # 키가 많으면 키 자체가 자료(이름 등)일 수 있으므로 가린다.
                walk(c, p + '/' + (k if len(v) <= 15 else '*'))
        elif isinstance(v, list):
            for c in v:
                walk(c, p + '[]')
        elif isinstance(v, str) and stem and stem in v:
            rec[2] = True

    walk(json.loads(data.decode('utf-8-sig') if isinstance(data, bytes) else data), '')
    emit('%s  키 경로 %d종류' % (pad, len(paths)))
    for p, (n, types, hit) in paths.items():
        emit('%s  %s x%d %s%s' % (pad, p or '/', n, ','.join(sorted(types)),
                                  '  <== 파일명이 여기 있음' if hit else ''))


def text(data, enc, pad):
    lines = data.decode(enc, 'ignore').splitlines()
    emit('%s  %d줄. 앞 5줄의 모양(글자는 가림):' % (pad, len(lines)))
    for ln in lines[:5]:
        emit('%s    %s' % (pad, mask(ln)), '%s    %s' % (pad, ln))


def probe(data, stem, label, raw_label, depth=0):
    k, pad = kind(data), '  ' * depth
    emit('%s%s: %s, %d바이트' % (pad, label, k, len(data)),
         '%s%s: %s, %d바이트' % (pad, raw_label, k, len(data)))
    if depth > 2:
        return
    try:
        if k == 'utf-16 글':
            data = data.decode('utf-16', 'ignore')
            k = {'<': 'xml', '{': 'json', '[': 'json'}.get(data.lstrip()[:1], k)
            if k == 'utf-16 글':
                data, k = data.encode('utf-8'), '글(utf-8)'
        if k == 'zip':
            z = zipfile.ZipFile(io.BytesIO(data))
            infos = [i for i in z.infolist() if not i.filename.endswith('/')]
            emit('%s  항목 %d개. 종류마다 첫 항목만 속을 본다.' % (pad, len(infos)))
            seen, shown = set(), 0
            for info in infos:
                d = z.read(info)
                kk = kind(d)
                if kk not in seen:
                    seen.add(kk)
                    probe(d, stem, mask(info.filename), info.filename, depth + 1)
                elif shown < 6:
                    shown += 1
                    emit('%s  %s: %s, %d바이트' % (pad, mask(info.filename), kk, len(d)),
                         '%s  %s: %s, %d바이트' % (pad, info.filename, kk, len(d)))
        elif k == 'gzip':
            probe(gzip.decompress(data), stem, '압축을 푼 내용', '압축을 푼 내용', depth + 1)
        elif k == 'xml':
            xml(data, stem, pad)
        elif k == 'json':
            js(data, stem, pad)
        elif k.startswith('글('):
            text(data, k[2:-1], pad)
        elif k in ('java 직렬화', '바이너리'):
            if k == '바이너리':
                emit('%s  엔트로피 %.1f/8 (7.5 이상이면 압축·암호화), 안에 묻힌 형식: %s' % (
                    pad, entropy(data), ', '.join(
                        '%s %d곳' % (n, data.count(m)) for m, n in MAGIC[:4] if m in data) or '없음'))
                binary(data, stem, pad)
            else:
                java(data, pad)
    except Exception as e:  # 한 부분이 실패해도 나머지 결과는 보여 준다.
        emit('%s  속을 읽지 못함: 종류=%s' % (pad, type(e).__name__))
        full.append(traceback.format_exc())


def payloads(data):
    """내용 자체와, 압축돼 있으면 한 겹 푼 내용."""
    yield data
    try:
        if data.startswith(b'PK\x03\x04'):
            z = zipfile.ZipFile(io.BytesIO(data))
            for info in z.infolist():
                yield z.read(info)
        elif data.startswith(b'\x1f\x8b'):
            yield gzip.decompress(data)
    except Exception:
        pass


def stem_hits(data, stem):
    """파일명(확장자 제외)이 내용에 나오는 횟수: (문자열 전체가 일치, 더 긴 값의 일부)"""
    whole = part = 0
    if len(stem) < 3:
        return 0, 0
    for p in payloads(data):
        for enc in ('utf-8', 'utf-16-le', 'utf-16-be'):
            s = stem.encode(enc)
            i = p.find(s)
            while i >= 0:
                if enc == 'utf-8' and i >= 2 and struct.unpack_from('>H', p, i - 2)[0] == len(s):
                    whole += 1
                else:
                    part += 1
                i = p.find(s, i + 1)
    return whole, part


def read(path):
    if os.path.getsize(path) > MAX_BYTES:
        raise OSError('너무 큼')
    with open(path, 'rb') as f:
        return f.read()


def one_file(path, title='파일'):
    data = read(path)
    stem = os.path.splitext(os.path.basename(path))[0]
    probe(data, stem, title, path)
    whole, part = stem_hits(data, stem)
    emit('파일명(확장자 제외)이 내용에 나오는 횟수: 문자열 전체 일치 %d, 더 긴 값의 일부 %d' % (whole, part))


def ext_of(path):
    e = os.path.splitext(path)[1].lower()
    return e if re.match(r'\.[a-z0-9_]{1,10}$', e) else mask(e) or '(없음)'


def folder(root):
    files, special = [], None
    for dp, _, fns in os.walk(root):
        files.extend(os.path.join(dp, fn) for fn in fns)
        if len(files) > 3000:
            break
    stats, unread, heads = collections.OrderedDict(), 0, collections.OrderedDict()
    for p in files[:3000]:
        if os.path.basename(p).lower() == 'testinfo.export' and not special:
            special = p
        try:
            d = read(p)
        except OSError:
            unread += 1
            continue
        rec = stats.setdefault((ext_of(p), kind(d)), [0, 0, len(d), len(d)])
        rec[0] += 1
        rec[1] += any(stem_hits(d, os.path.splitext(os.path.basename(p))[0]))
        rec[2], rec[3] = min(rec[2], len(d)), max(rec[3], len(d))
        heads.setdefault(ext_of(p), []).append(d[:16])
    emit('폴더: 파일 %d개 (읽지 못함·너무 큼 %d개)' % (len(files), unread), '폴더 %s' % root)
    emit('  확장자      형식            개수  자기 파일명이 내용에 있는 파일  크기(최소~최대 바이트)')
    for (e, k), (n, hit, lo, hi) in sorted(stats.items(), key=lambda x: -x[1][0])[:12]:
        emit('  %-11s %-15s %4d  %4d                            %d~%d' % (e, k, n, hit, lo, hi))
    if len(stats) > 12:
        emit('  ... 그 밖에 %d종류' % (len(stats) - 12))
    # 여러 파일의 첫머리가 같으면 그 부분은 자료가 아니라 형식 표시이므로 그대로 보여 준다.
    for e, hs in sorted(heads.items(), key=lambda x: -len(x[1]))[:3]:
        if len(hs) >= 3:
            common = os.path.commonprefix(hs)
            emit('  %s 파일 %d개의 첫머리 공통 부분 %d바이트: %s' % (e, len(hs), len(common), ' '.join('%02x' % c for c in common)))
    if special:
        one_file(special, 'testinfo.export')
    else:
        emit('testinfo.export 파일 없음')


def run(target):
    """화면에 찍을 줄들을 돌려준다. 가리지 않은 전체 내용은 실행한 폴더의 파일에 쓴다."""
    del out[:], full[:]
    try:
        if os.path.isdir(target):
            folder(target)
        else:
            one_file(target)
    except Exception as e:
        emit('오류: 종류=%s. 할 일: 경로가 맞는지, 읽을 수 있는 파일인지 확인하고 다시 실행' % type(e).__name__)
        full.append(traceback.format_exc())
    with open(FULL_NAME, 'w', encoding='utf-8') as f:
        f.write('\n'.join(full))
    lines = [ln[:SCREEN_COLS] for ln in out]
    if len(lines) > SCREEN_LINES - 2:
        cut = len(lines) - (SCREEN_LINES - 2)
        lines = lines[:SCREEN_LINES - 2] + ['... %d줄 생략' % cut]
    return lines + ['가리지 않은 전체 내용(이 PC에서만 볼 것): 실행한 폴더의 %s' % FULL_NAME]


def main():
    warnings.simplefilter('ignore')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    if len(sys.argv) != 2:
        print('사용: python probe.py "<파일 또는 폴더>"')
        return
    lines = run(sys.argv[1])
    os.system('cls' if os.name == 'nt' else 'clear')  # 고정된 명령만 넘긴다(입력값 없음)
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
