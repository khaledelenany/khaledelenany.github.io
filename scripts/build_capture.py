import json, os, re

GRID = '/downloads/igexport/grid_full.json'
CUR = '/workspace/ig/all/cur'
OUT = '/workspace/ig/capture_posts.json'
MARKER = 'khaledelenany.archive'
STOPS = ['No comments yet.', 'Start the conversation.', 'Add a comment', 'More posts',
         'Comments on this post', 'View more comments', 'Log in to like or comment',
         'More posts from']
JUNK = re.compile(r'^(\u2022|•|Edited|Follow|[\u00a0\s]*|\d+\s*[hdwm]|\d{1,2}\s+\w+\s+\d{4}|\d{4}-\d{2}-\d{2})$')
MONTHS = {'يناير':1,'فبراير':2,'مارس':3,'أبريل':4,'ابريل':4,'مايو':5,'يونيو':6,'يوليو':7,
          'أغسطس':8,'اغسطس':8,'سبتمبر':9,'أكتوبر':10,'اكتوبر':10,'نوفمبر':11,'ديسمبر':12}


def ardate(s):
    m = re.search(r'(\d{1,2})\s+([\u0600-\u06FF]+)\s+(\d{4})', s or '')
    if m and m.group(2) in MONTHS:
        return '%04d-%02d-%02d' % (int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))
    m = re.search(r'(\d{4})-(\d{2})-(\d{2})', s or '')
    return m.group(0) if m else None


def caption_from(text):
    if not text:
        return ''
    t = text.replace('\r', '')
    cut = len(t)
    for s in STOPS:
        i = t.find(s)
        if i != -1:
            cut = min(cut, i)
    t = t[:cut]
    idxs = [m.start() for m in re.finditer(re.escape(MARKER), t)]
    if not idxs:
        return ''
    lines = t[idxs[-1] + len(MARKER):].split('\n')
    i = 0
    while i < len(lines) and JUNK.match(lines[i].strip()):
        i += 1
    return '\n'.join(lines[i:]).strip()



JUNKPAT = re.compile(r'^(Like\b|Reply\b|Original audio|Photo available on app|View insights|Boost|Follow\b|Add a comment|Suggested for you|More posts|Log in|Sign up|See more posts|No comments yet|Start the conversation|Comments on this post)', re.I)
UIPHRASES = ['Suggested for you', 'View insights', 'Boost post', 'Boost reel', 'Photo available on app',
             'Add a comment', 'No comments yet', 'Start the conversation', 'More posts from',
             'Comments on this post', 'Log in to like or comment', 'See more posts']


def looks_like_junk(c):
    c = (c or '').strip()
    if not c:
        return True
    if JUNKPAT.match(c):
        return True
    if any(x in c for x in UIPHRASES):
        return True
    # account-name style: short, no Arabic, contains the page separator
    if len(c) < 40 and '\u2022' in c:
        return True
    if len(c) < 20 and not re.search(r'[\u0600-\u06FF]', c):
        return True
    if re.fullmatch(r'[A-Za-z0-9_.\-\u2022 ]{0,40}', c) and len(c) < 30:
        return True
    return False


grid = json.load(open(GRID))
posts, missing_cap = [], []
for t in grid:
    code = t.get('code')
    f = os.path.join(CUR, code + '.json')
    if not os.path.exists(f):
        continue
    try:
        r = json.load(open(f))
    except Exception:
        continue
    txt = r.get('text') or ''
    if 'Log into Instagram' in txt:
        continue
    items = r.get('items') or []
    cover = r.get('cover') or ''
    if not items and not cover:
        continue
    cap = caption_from(txt)
    alt = (t.get('alt') or '').strip()
    if not cap and alt and not alt.startswith(('Photo by', 'Video by')):
        cap = alt
    if looks_like_junk(cap):
        cap = ''
    date = t.get('date') or ardate(cap) or ardate(alt) or ''
    if not cap:
        missing_cap.append(code)
    posts.append({'pos': t.get('pos'), 'code': code,
                  'url': 'https://www.instagram.com/p/%s/' % code,
                  'date': date, 'video': bool(r.get('video')), 'cover': cover,
                  'items': [] if r.get('video') else items,
                  'caption': cap, 'alt': alt})

posts.sort(key=lambda p: (p['pos'] is None, p['pos']))
json.dump(posts, open(OUT, 'w'), ensure_ascii=False)
print('posts built:', len(posts))
print('photos:', sum(len(p['items']) for p in posts), 'videos:', sum(1 for p in posts if p['video']))
print('no caption:', len(missing_cap), missing_cap[:6])
print('no date:', sum(1 for p in posts if not p['date']), [p['code'] for p in posts if not p['date']][:6])
junk = [p['code'] for p in posts if re.match(r'^(Edited|\u2022|•|\d+\s*[hdwm])', p['caption'])]
print('captions starting with junk:', len(junk), junk[:5])
# completeness check vs tile alt for videos
mism = []
for p in posts:
    alt = p['alt']
    if p['video'] and alt and not alt.startswith(('Photo by', 'Video by')):
        a = re.sub(r'\s+', ' ', alt).strip()
        c = re.sub(r'\s+', ' ', p['caption']).strip()
        if c and a != c:
            mism.append((p['code'], len(c), len(a)))
print('video captions differing from tile alt:', len(mism), mism[:5])
