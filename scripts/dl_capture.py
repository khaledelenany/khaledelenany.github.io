import json, os, sys, urllib.request, concurrent.futures

SRC = '/workspace/ig/capture_posts.json'
OUT = '/downloads/igexport/capture'
dry = '--dry' in sys.argv
posts = json.load(open(SRC))
wall = set(open('/workspace/ig/wall.txt').read().split()) if os.path.exists('/workspace/ig/wall.txt') else set()
stale = 0
for p in posts:
    if p['code'] in wall:
        for f in os.listdir(OUT) if os.path.isdir(OUT) else []:
            if f.startswith(p['code'] + '_'):
                try:
                    os.remove(os.path.join(OUT, f)); stale += 1
                except Exception:
                    pass
print('removed stale files for previously-gated posts:', stale)
jobs = []
for p in posts:
    if p['video']:
        if p['cover']:
            jobs.append((p['cover'], '%s_cover.jpg' % p['code']))
    else:
        for j, u in enumerate(p['items']):
            jobs.append((u, '%s_%02d.jpg' % (p['code'], j)))
print('posts', len(posts), 'jobs', len(jobs))
if dry:
    have = sum(1 for u, n in jobs if os.path.exists(os.path.join(OUT, n)) and os.path.getsize(os.path.join(OUT, n)) > 1000)
    print('already on disk:', have, 'to fetch:', len(jobs) - have)
    sys.exit(0)

os.makedirs(OUT, exist_ok=True)

def get(job):
    u, name = job
    p = os.path.join(OUT, name)
    if os.path.exists(p) and os.path.getsize(p) > 1000:
        return 0
    try:
        req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=25) as r, open(p + '.part', 'wb') as f:
            f.write(r.read())
        os.replace(p + '.part', p)
        return 1
    except Exception as e:
        return -1

ok = fail = 0
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
    for r in ex.map(get, jobs):
        if r == 1: ok += 1
        elif r == -1: fail += 1
print('downloaded', ok, 'failed', fail, 'files', len(os.listdir(OUT)))
