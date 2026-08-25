# -*- coding: utf-8 -*-
"""절별 해설 조각(JSON)을 한 벌의 문제 해설 HTML 로 조립한다.

    python build_problem.py <sections.json> <출력.html> --problem <problem.json>

이 스크립트가 하는 일은 조립보다 **검사**가 크다.
문제 해설에서 사고가 나는 곳은 정해져 있다.

  · 소문항 하나를 조용히 건너뛴다 (특히 배점 작은 그리기 문항)
  · 설명한 적 없는 용어를 풀이에서 쓴다 (읽는 사람이 거기서 막힌다)
  · 앞에서 "이 쪽을 보라" 해 놓고 본문에서 근거를 안 단다

셋 다 눈으로는 안 보인다. 그래서 기계가 먼저 걸러 준다.

sections.json
    [{"id":"s0","kind":"intro","title":"…","lead":"…","html":"…"},
     {"id":"a","kind":"part","part":"a","title":"…","meta":"10점 · 슬라이드 13쪽","html":"…"}]

problem.json
    {"exam":"…","number":"6","points":40,
     "slides":[{"page":12,"what":"…","key":true}, …],
     "parts":[{"id":"a","points":10,"answer":"…","slides":[12,13]}, …],
     "terms":["소수 캐리어","확산거리 L", …]}
"""
import io
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
CSS_PATH = os.path.join(HERE, '..', 'references', 'style.css')

MIN_KB, MAX_KB = 25, 55


def load_css():
    if os.path.exists(CSS_PATH):
        return io.open(CSS_PATH, encoding='utf-8').read()
    sys.exit('style.css 를 못 찾음: %s' % CSS_PATH)


def strip_tags(h):
    """태그를 걷어낸 본문. 용어가 '실제 글' 에 나왔는지 보려면 필요하다."""
    return re.sub(r'<[^>]+>', ' ', h)


def check_parts(secs, prob):
    """소문항을 하나도 안 빠뜨렸는지. 이 스킬에서 가장 중요한 검사."""
    warn = []
    want = [p['id'] for p in prob.get('parts', [])]
    have = [s.get('part') for s in secs if s.get('kind') == 'part']

    for pid in want:
        if pid not in have:
            pts = next((p.get('points') for p in prob['parts'] if p['id'] == pid), '?')
            warn.append('소문항 빠짐 : %s) [%s점] 을 다룬 절이 없음' % (pid, pts))
    for pid in have:
        if pid and pid not in want:
            warn.append('problem.json 에 없는 소문항 절 : %s)' % pid)
    if len(have) != len(set(have)):
        warn.append('같은 소문항을 두 절이 다룸')

    # 소문항 절마다 최종 답 상자가 하나는 있어야 한다.
    # 풀이만 늘어놓고 답을 안 박으면 시험장에서 못 쓴다.
    for s in secs:
        if s.get('kind') != 'part':
            continue
        n = s['html'].count('class="ans"')
        if n == 0:
            warn.append('%s) 에 답 상자(div.ans)가 없음 — 최종 답을 꺼낼 것' % s.get('part'))
    return warn


def check_terms(secs, prob):
    """풀이에서 쓸 용어가 설명되고 쓰였는지.

    두 가지를 모두 통과로 본다.
      · 도입부(kind=intro)에 나온다        — 미리 풀어 두는 경우
      · 처음 쓰는 자리에서 <b>굵게</b> 표시  — 그 자리에서 푸는 경우

    둘째를 허용하는 이유가 있다. 확산거리처럼 **쓸 자리에 가서 푸는 편이 나은 용어**가 있다.
    앞에서 미리 설명해 봐야 왜 필요한지 모르는 채로 읽게 되고, 정작 쓸 때는 잊는다.
    대신 규칙을 하나 둔다 — **처음 쓸 때 굵게 하고 원어를 붙인다.**
    그러면 읽는 사람이 "여기가 이 낱말이 처음 나오는 자리" 임을 눈으로 안다.
    """
    warn = []
    terms = prob.get('terms', [])
    if not terms:
        warn.append('problem.json 에 terms 가 비어 있음 — 풀이에서 쓸 용어를 먼저 뽑을 것')
        return warn

    intro = strip_tags(' '.join(s['html'] for s in secs if s.get('kind') == 'intro'))
    bold = ' '.join(re.findall(r'<b>(.*?)</b>', ' '.join(s['html'] for s in secs), re.S))
    bold = strip_tags(bold)
    body = strip_tags(' '.join(s['html'] for s in secs))

    for t in terms:
        # 괄호 안 보조 표기는 떼고 핵심 낱말로 찾는다. "δ(과잉분)" → "δ"
        key = re.split(r'[(（]', t)[0].strip()
        if not key:
            continue
        if key in intro or key in bold:
            continue
        if key in body:
            warn.append('설명 없이 쓰인 용어 : "%s" — 처음 쓰는 자리에서 <b>굵게</b> 하고 뜻을 붙일 것' % t)
        else:
            warn.append('안 쓰인 용어 : "%s" — 풀이에 안 나오면 terms 에서 뺄 것' % t)
    return warn


def check_slides(secs, prob):
    """지도에 올린 슬라이드가 본문에서 실제로 근거로 쓰였는지."""
    warn = []
    body = ' '.join(s['html'] for s in secs)
    cited = set(re.findall(r'(\d+)\s*쪽', strip_tags(body)))
    for sl in prob.get('slides', []):
        if str(sl['page']) not in cited:
            warn.append('인용 안 된 슬라이드 : %d쪽 (%s) — 본문에서 근거를 달거나 지도에서 뺄 것'
                        % (sl['page'], sl.get('what', '')[:30]))
    if not re.search(r'class="slide"', body):
        warn.append('span.slide 근거 표시가 하나도 없음 — 단계마다 어느 쪽에서 왔는지 달 것')
    return warn


def check_structure(secs, html):
    """고정 절(문제 읽기 / 답안 전문)과 분량."""
    warn = []
    text = strip_tags(html)
    if 'qbox' not in html:
        warn.append('문제 원문 상자(div.qbox)가 없음 — 원문과 번역을 나란히 놓을 것')
    if '답안' not in ' '.join(s['title'] for s in secs):
        warn.append('"답안 그대로 옮겨 쓰기" 절이 없음 — 시험지에 옮길 전문이 있어야 함')
    kb = len(html.encode('utf-8')) / 1024
    if kb < MIN_KB:
        warn.append('%.0f KB. %d KB 아래면 용어를 안 푼 것' % (kb, MIN_KB))
    elif kb > MAX_KB:
        warn.append('%.0f KB. %d KB 위면 문제 하나 해설로는 너무 김' % (kb, MAX_KB))
    for s in secs:
        if len(s['html']) < 300:
            warn.append('"%s" 절이 너무 짧음 (%d자). 채우다 만 것 아닌지' % (s['title'], len(s['html'])))
    return warn


def check_markup(secs):
    warn = []
    ids = [s['id'] for s in secs]
    if len(ids) != len(set(ids)):
        warn.append('절 id 가 겹침')
    for s in secs:
        h, t = s['html'], s['title']
        for tag in ('div', 'span', 'table', 'ul', 'ol', 'h3'):
            o = len(re.findall(r'<%s[ >]' % tag, h))
            c = len(re.findall(r'</%s>' % tag, h))
            if o != c:
                warn.append('"%s" 절 <%s> 태그 짝이 안 맞음 (%d/%d)' % (t, tag, o, c))
        if re.search(r'<(h1|h2|section)[ >]', h):
            warn.append('"%s" 절에 h1/h2/section 이 있음. h3 만 쓸 것' % t)
        if '<table' in h and h.count('<div class="scroll"') < h.count('<table'):
            warn.append('"%s" 절의 표가 <div class="scroll"> 로 안 감싸짐' % t)
    return warn


def build(secs, prob, title):
    toc = ''.join('<li><a href="#%s">%s</a></li>' % (s['id'], s['title']) for s in secs)
    body = []
    for i, s in enumerate(secs, 1):
        cls = ' class="q"' if s.get('kind') == 'part' else ''
        num = s.get('part') if s.get('kind') == 'part' else str(i)
        meta = ('&nbsp;<span style="font-size:.8rem;color:var(--dim);font-weight:400">%s</span>'
                % s['meta']) if s.get('meta') else ''
        body.append('<h2 id="%s"%s><span class="n">%s</span>%s%s</h2>'
                    % (s['id'], cls, num, s['title'], meta))
        if s.get('lead'):
            body.append('<p class="lead">%s</p>' % s['lead'])
        body.append(s['html'])

    kicker = '%s · %s번 [%s점]' % (prob.get('exam', ''), prob.get('number', ''), prob.get('points', ''))
    return ('<!doctype html>\n<html lang="ko">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            '<title>%s</title>\n<style>%s</style>\n</head>\n<body>\n<div class="wrap">\n'
            '<header><div class="kicker">%s</div>\n<h1>%s</h1>\n'
            '<p class="sub">%s</p></header>\n'
            '<div class="toc"><ol>%s</ol></div>\n%s\n</div>\n</body>\n</html>\n'
            % (title, load_css(), kicker, '이 문제 하나를 풀기 위한 전부',
               '그 과목을 하나도 모르는 상태에서 시작해서, 답안을 쓰는 데까지',
               toc, '\n'.join(body)))


def main():
    args = list(sys.argv[1:])
    prob_path = None
    if '--problem' in args:
        k = args.index('--problem')
        prob_path = args[k + 1]
        del args[k:k + 2]
    if len(args) < 2 or not prob_path:
        sys.exit(__doc__)

    src, out = args[0], args[1]
    secs = json.load(io.open(src, encoding='utf-8'))
    prob = json.load(io.open(prob_path, encoding='utf-8'))
    title = '%s %s번 완전 해설' % (prob.get('exam', ''), prob.get('number', ''))
    html = build(secs, prob, title)

    warn = (check_parts(secs, prob) + check_terms(secs, prob) + check_slides(secs, prob)
            + check_structure(secs, html) + check_markup(secs))

    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    io.open(out, 'w', encoding='utf-8').write(html)

    parts = [s for s in secs if s.get('kind') == 'part']
    print('저장 : %s' % out)
    print('절 %d (소문항 %d/%d) · 답 상자 %d · 단계 %d · 슬라이드 근거 %d · %.0f KB'
          % (len(secs), len(parts), len(prob.get('parts', [])),
             html.count('class="ans"'), html.count('class="step"'),
             html.count('class="slide"'), len(html.encode('utf-8')) / 1024))
    print('용어 %d 개 · 지도에 올린 슬라이드 %d 쪽'
          % (len(prob.get('terms', [])), len(prob.get('slides', []))))

    print()
    if warn:
        print('경고 %d 건 — 고치고 다시 돌릴 것' % len(warn))
        for w in warn:
            print('  · %s' % w)
        sys.exit(1)

    print('검사 통과.')
    print('마지막으로 사람이 할 일 : 소문항 답 %d 개를 손으로 푼 답과 대조할 것.'
          % len(prob.get('parts', [])))
    for p in prob.get('parts', []):
        print('  %s) %s' % (p['id'], p.get('answer', '')))


if __name__ == '__main__':
    main()
