import json, os, re, html, shutil, sys, time, hashlib

BASE = '/downloads/igexport'
SRC = os.path.join(BASE, 'extracted')
SITE = os.path.join(BASE, 'site')
CAP = json.load(open('/workspace/ig/capture_posts.json'))
order_file = os.path.join(BASE, 'order.json')

AR_MONTHS = {1:'يناير',2:'فبراير',3:'مارس',4:'أبريل',5:'مايو',6:'يونيو',7:'يوليو',8:'أغسطس',9:'سبتمبر',10:'أكتوبر',11:'نوفمبر',12:'ديسمبر'}
AR_D = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')
def ard(x): return str(x).translate(AR_D)
def esc(s): return html.escape(s, quote=True)

def isodate(s):
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s or '')
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), 0, 0) if m else None

posts = []
last = None
for p in CAP:
    d = isodate(p.get('date'))
    if not d and last: d = last
    if not d: continue
    last = d
    video = bool(p.get('video'))
    if video:
        imgs = ['media/%s_cover.jpg' % p['code']] if p.get('cover') else []
    else:
        imgs = ['media/%s_%02d.jpg' % (p['code'], j) for j in range(len(p['items']))]
    if not imgs: continue
    posts.append({'code': p['code'], 'd': d, 'caption': p['caption'] or '',
                  'imgs': imgs, 'videos': 1 if video else 0,
                  'link': p['url'] if video else ''})
print('posts from capture:', len(posts))

def out_img(m):
    return m
def fmt_date(d):
    y, mth, day, hh, mm = d
    return f"{ard(day)} {AR_MONTHS[mth]} {ard(y)}"
def first_line(c, n=110):
    for line in c.split('\n'):
        line = line.strip()
        if line: return line if len(line) <= n else line[:n].rstrip() + '…'
    return ''

FONTS = open(os.path.join(SITE, 'assets/fonts/fonts.css'), encoding='utf-8').read()
FONTS = FONTS.replace('url(cairo-', 'url(fonts/cairo-').replace('url(tajawal-', 'url(fonts/tajawal-')
EMOJI = open(os.path.join(BASE, 'preview/fonts/emoji.css'), encoding='utf-8').read()

for f in os.listdir(os.path.join(BASE, 'preview/fonts')):
    if f.startswith('emoji-') and f.endswith('.woff2'):
        shutil.copy(os.path.join(BASE, 'preview/fonts', f), os.path.join(SITE, 'assets/fonts', f))

CSS = open(os.path.join(BASE,'style.src.css'), encoding='utf-8').read()

PER = 24
pages = [posts[i:i+PER] for i in range(0, len(posts), PER)]
NIMG = sum(len(p['imgs']) for p in posts if not p['videos'])
NPOST = len(posts)

def page_name(i, en=False):
    n = 'index.html' if i == 0 else 'page-%d.html' % (i + 1)
    return ('en/' + n) if en else n

LANG = {
    'ar': dict(dir='rtl', lang='ar', prefix='', up='', home='index.html',
               brand='أرشيف <span>خالد العناني</span>', name='أرشيف خالد العناني',
               kicker='أرشيف', h1='خالد العناني', cta='تصفّح الأخبار',
               count='%s خبرًا · %s صورة', count_one='%s صورة',
               open_post='افتح الخبر', back='كل الأخبار', prev='السابق', nxt='التالي',
               about='نبذة عنه', honours='تكريمات', switch='English', switch_href_prefix='en/',
               date=lambda d: fmt_date(d), num=lambda x: ard(x),
               foot_count='%s خبرًا', about_title='نبذة عنه', honours_title='تكريمات',
               placeholder='النص قيد الإعداد.',
               video_link='مشاهدة الفيديو على إنستغرام', video_note='هذا المنشور فيديو، ويظهر هنا بصورته الأولى فقط.'),
    'en': dict(dir='ltr', lang='en', prefix='en/', up='../', home='index.html',
               brand='Archive of <span>Khaled El-Enany</span>', name='Khaled El-Enany',
               kicker='Archive', h1='Khaled El-Enany', cta='Browse the news',
               count='%s posts · %s photos', count_one='%s photos',
               open_post='Open post', back='All news', prev='Previous', nxt='Next',
               about='About', honours='Honours', switch='العربية', switch_href_prefix='../',
               date=lambda d: fmt_date_en(d), num=lambda x: str(x),
               foot_count='%s posts', about_title='About', honours_title='Honours',
               placeholder='Text to come.',
               video_link='Watch the video on Instagram', video_note='This post is a video; only its cover image is shown here.'),
}

EN_MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December']
def fmt_date_en(d):
    y, m, day, hh, mm = d
    return '%d %s %d' % (day, EN_MONTHS[m-1], y)

def head(L, title, asset='assets/'):
    return ('<!doctype html><html lang="%s" dir="%s"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<script>try{var q=location.search,m=q.match(/theme=(dark|light)/);var t=m?m[1]:localStorage.getItem("theme");if(t)document.documentElement.dataset.theme=t;}catch(e){}</script>'
            '<title>%s</title><link rel="stylesheet" href="%sstyle.css"></head><body class="%s">'
            % (L['lang'], L['dir'], esc(title), asset, L['lang']))

def topbar(L, here):
    sw = L['switch_href_prefix'] + here
    return ('<div class="topbar"><div class="inner">'
            '<a class="brand" href="%s">%s</a>'
            '<nav class="nav"><a href="about.html">%s</a><a href="honours.html">%s</a>'
            '<a class="lang" href="%s">%s</a></nav>'
            '<div class="count">%s</div></div></div>'
            % (L['home'], L['brand'], L['about'], L['honours'],
               sw, L['switch'], L['count'] % (L['num'](NPOST), L['num'](NIMG))))

SECTIONS = [
    ('all',         'الكل',      'All',        []),
    ('unesco',      'اليونسكو',  'UNESCO',     ['يونسكو', 'unesco']),
    ('antiquities', 'الآثار',    'Antiquities',['آثار', 'الآثار', 'تراث', 'متحف', 'مصريات', 'heritage', 'museum', 'archaeolog', 'egyptolog']),
    ('tourism',     'السياحة',   'Tourism',    ['سياحة', 'السياحة', 'tourism', 'tourist']),
]

def matches(p, kws):
    if not kws: return True
    c = (p['caption'] or '').lower()
    return any(k.lower() in c for k in kws)

def section_href(slug, en):
    n = 'index.html' if slug == 'all' else 'section-%s.html' % slug
    return ('en/' + n) if en else n

def strip(L, en, active):
    parts = []
    for slug, ar, eng, kws in SECTIONS:
        label = eng if en else ar
        cls = ' class="on"' if slug == active else ''
        parts.append('<a%s href="%s">%s</a>' % (cls, os.path.basename(section_href(slug, en)), label))
    btn = '<button class="themebtn" type="button" onclick="var d=document.documentElement;var n=(d.dataset.theme===\'dark\')?\'light\':\'dark\';d.dataset.theme=n;try{localStorage.setItem(\'theme\',n)}catch(e){}">%s</button>' % ('\u2600' if True else '')
    return '<div class="sections"><div class="inner">%s%s</div></div>' % (''.join(parts), btn)


ABOUT_AR = [
    (None, [
        'الدكتور خالد أحمد العناني علي عز (خالد العناني)، عالم مصريات وأكاديمي وسياسي مصري، وُلد في 14 مارس 1971 بمحافظة الجيزة (نشأ في جزيرة الروضة بالقاهرة). درس في مدرسة فرنسية (ليسيه لا ليبرتي) وحصل على البكالوريا العلمية عام 1988.',
    ]),
    ('الدراسة والمؤهلات', [
        'بكالوريوس الإرشاد السياحي (القسم الفرنسي) من كلية السياحة والفنادق بجامعة حلوان عام 1992، وعُيّن معيدًا في الكلية نفسها عام 1993.',
        'ماجستير في علم المصريات من جامعة حلوان عام 1996 (بحث عن معابد رمسيس الثاني في النوبة).',
        'دبلوم الدراسات المعمقة (DEA) ثم الدكتوراه في علم المصريات من جامعة بول فاليري – مونبلييه 3 بفرنسا (1997–2001).',
        'حصل لاحقًا على دكتوراه فخرية من الجامعة نفسها عام 2024.',
        'يتحدث العربية والفرنسية والإنجليزية بطلاقة، ودرّس اللغة المصرية القديمة والحضارة والآثار في جامعات مصرية ودولية (منها مونبلييه، باليرمو في إيطاليا، وبراندنبورغ في ألمانيا).',
    ]),
    (None, [
        'بدأ حياته المهنية مرشدًا سياحيًا، ثم تدرج أكاديميًا في جامعة حلوان لأكثر من 30 عامًا: أستاذ علم المصريات، رئيس قسم الإرشاد السياحي، مدير مركز التعليم المفتوح، ووكيل كلية السياحة والفنادق لشؤون التعليم والطلاب. عمل باحثًا مشاركًا وخبيرًا وعضوًا في المجالس العلمية والإدارية بالمعهد الفرنسي للآثار الشرقية بالقاهرة (IFAO) لنحو 15 عامًا، وكان أستاذًا زائرًا في جامعة مونبلييه مرات متعددة بين 2006 و2023. عضو فخري في الجمعية الفرنسية لعلم المصريات وعضو مراسل لمعهد الآثار الألماني ببرلين.',
    ]),
    ('المناصب الإدارية والوزارية', [
        'المشرف العام/مدير المتحف القومي للحضارة المصرية (2014–2016).',
        'المشرف العام/مدير المتحف المصري بالقاهرة (2015–2016).',
        'وزير الآثار (23 مارس 2016 – 21 ديسمبر 2019).',
        'وزير السياحة والآثار (22 ديسمبر 2019 – 13 أغسطس 2022)، وهو أول من جمع الحقيبتين معًا منذ فصلهما عام 1966، وأدار قطاعًا يضم عشرات الآلاف من الموظفين وآلاف المواقع الأثرية والمتاحف والمنشآت السياحية.',
    ]),
    ('أبرز الإنجازات', [
        'أشرف على تطوير وإنشاء عدد من المتاحف (منها المتحف القومي للحضارة المصرية بالتعاون مع اليونسكو، والمتحف المصري الكبير)، ونقل المومياوات الملكية في الموكب الذهبي الشهير عام 2021 من المتحف المصري بالتحرير إلى متحف الحضارة، وافتتاح طريق الكباش بالأقصر، وترميم مواقع أثرية مهمة، وإطلاق استراتيجية السياحة المستدامة، وتعزيز التعاون الدولي وحماية التراث.',
    ]),
    ('الأوسمة والتكريمات', [
        'وسام فارس في الفنون والآداب (فرنسا، 2015).',
        'وسام الاستحقاق (بولندا، 2020).',
        'وسام الشمس المشرقة (اليابان، 2021).',
        'وسام فارس جوقة الشرف (فرنسا، 2025).',
        'سفير السياحة الثقافية لدى منظمة السياحة العالمية (2024)، وراعٍ لصندوق التراث العالمي الأفريقي (2025).',
    ]),
    ('المدير العام لليونسكو', [
        'في 6 أكتوبر 2025 فاز بانتخابات المجلس التنفيذي لليونسكو بـ55 صوتًا من أصل 57، وأصبح المدير العام الثاني عشر للمنظمة للفترة 2025–2029 (تولى المنصب رسميًا في نوفمبر 2025)، ليكون أول عربي وأول مصري وثاني أفريقي يتولى هذا المنصب منذ تأسيس المنظمة. وفي 6 نوفمبر 2025 انتخبه المؤتمر العام لليونسكو مديرًا عامًا بـ172 صوتًا من أصل 174، لفترة ولاية مدتها أربع سنوات. ركز حملته على رؤية «يونسكو للناس» والشمولية والشفافية وتحديث المنظمة.',
    ]),
    (None, [
        'خالد العناني يجمع بين الدقة العلمية والخبرة الإدارية والعلاقات الدولية في مجال التراث والثقافة والسياحة.',
    ]),
]

ABOUT_EN = [
    (None, [
        'Dr Khaled Ahmed El-Enany Ali Ezz (Khaled El-Enany) is an Egyptian Egyptologist, academic and politician, born on 14 March 1971 in Giza governorate and raised on Rhoda Island in Cairo. He attended a French school (Lycée de la Liberté) and took the scientific baccalaureate in 1988.',
    ]),
    ('Study and qualifications', [
        'A bachelor’s degree in tourist guidance (French section) from the Faculty of Tourism and Hotels at Helwan University in 1992, and appointed assistant lecturer at the same faculty in 1993.',
        'A master’s degree in Egyptology from Helwan University in 1996 (a study of the temples of Ramesses II in Nubia).',
        'A diploma of advanced studies (DEA) and then a doctorate in Egyptology at Paul-Valéry University, Montpellier 3, France (1997–2001).',
        'He later received an honorary doctorate from the same university in 2024.',
        'He speaks Arabic, French and English fluently, and has taught the ancient Egyptian language, civilisation and archaeology at Egyptian and international universities, among them Montpellier, Palermo in Italy and Brandenburg in Germany.',
    ]),
    (None, [
        'He began his career as a tour guide, then rose through Helwan University over more than 30 years: professor of Egyptology, head of the tourist guidance department, director of the open education centre, and vice-dean of the Faculty of Tourism and Hotels for education and student affairs. He worked as an associate researcher, expert and member of the scientific and administrative councils of the French Institute for Oriental Archaeology in Cairo (IFAO) for about 15 years, and was a visiting professor at Montpellier several times between 2006 and 2023. He is an honorary member of the French Society of Egyptology and a corresponding member of the German Archaeological Institute in Berlin.',
    ]),
    ('Administrative and ministerial posts', [
        'Director-general of the National Museum of Egyptian Civilisation (2014–2016).',
        'Director-general of the Egyptian Museum in Cairo (2015–2016).',
        'Minister of Antiquities (23 March 2016 – 21 December 2019).',
        'Minister of Tourism and Antiquities (22 December 2019 – 13 August 2022), the first to hold both portfolios together since they were separated in 1966, running a sector of tens of thousands of employees and thousands of archaeological sites, museums and tourism establishments.',
    ]),
    ('Main achievements', [
        'He oversaw the development and creation of a number of museums, among them the National Museum of Egyptian Civilisation in cooperation with UNESCO and the Grand Egyptian Museum, the transfer of the royal mummies in the celebrated Golden Parade of 2021 from the Egyptian Museum in Tahrir to the Museum of Civilisation, the opening of the Avenue of the Sphinxes in Luxor, the restoration of major archaeological sites, the launch of a sustainable tourism strategy, and the strengthening of international cooperation and heritage protection.',
    ]),
    ('Honours', [
        'Knight of the Order of Arts and Letters (France, 2015).',
        'Order of Merit (Poland, 2020).',
        'Order of the Rising Sun (Japan, 2021).',
        'Knight of the Legion of Honour (France, 2025).',
        'Special Ambassador for Cultural Tourism at UN Tourism (2024), and patron of the African World Heritage Fund (2025).',
    ]),
    ('Director-General of UNESCO', [
        'On 6 October 2025 he won the UNESCO Executive Board vote with 55 votes out of 57, and became the twelfth Director-General of the Organisation for the term 2025–2029, taking office in November 2025. He is the first Arab and the first Egyptian, and the second African, to hold the post since the Organisation was founded. On 6 November 2025 the General Conference elected him with 172 votes out of 174, for a four-year term. His campaign centred on the vision “UNESCO for the people”, on inclusion, transparency and modernising the Organisation.',
    ]),
    (None, [
        'Khaled El-Enany combines scholarly rigour with administrative experience and international relations in heritage, culture and tourism.',
    ]),
]

ARD_MAP = str.maketrans('0123456789','٠١٢٣٤٥٦٧٨٩')
HONOURS = [
    ('فارس وسام الفنون والآداب، فرنسا', 'Knight of the Order of Arts and Letters, France', '2015', [1812]),
    ('صليب الضابط في وسام استحقاق جمهورية بولندا', "Officer's Cross of the Order of Merit of the Republic of Poland", '2020', [1201]),
    ('وسام الشمس المشرقة، النجمة الذهبية والفضية، اليابان', 'Order of the Rising Sun, Gold and Silver Star, Japan', '2021', []),
    ('الدكتوراه الفخرية من جامعة بول فاليري مونبلييه ٣، فرنسا', 'Honorary Doctorate, Paul-Valery Montpellier 3, France', '2024', []),
    ('فارس وسام جوقة الشرف الوطني، فرنسا', 'Knight of the National Order of the Legion of Honour, France', '2025', [596, 597]),
]
ROLES = [
    ('سفير خاص للسياحة الثقافية لدى منظمة السياحة العالمية', 'Special Ambassador for Cultural Tourism, UN Tourism', '2024', []),
    ('راعٍ لصندوق التراث العالمي الأفريقي', 'Patron of the African World Heritage Fund', '2025', []),
]

def honours_html(L, en):
    def block(title, rows):
        out = ['<h2 class="h2">%s</h2><ul class="honours">' % title]
        for ar, eng, year, pos in rows:
            name = eng if en else ar
            links = ''
            if pos:
                if len(pos) == 1:
                    ls = ['<a href="post-%04d.html">%s</a>' % (pos[0], 'Read the post' if en else 'اقرأ الخبر')]
                else:
                    ls = ['<a href="post-%04d.html">%s</a>' % (n, ('Read the post %s' if en else 'اقرأ الخبر %s')
                          % (str(i + 1) if en else '١٢٣٤٥'[i]))
                          for i, n in enumerate(pos)]
                links = '<div class="hlinks">%s</div>' % ' · '.join(ls)
            else:
                links = '<div class="hlinks none">%s</div>' % ('No post in the archive covers this yet.'
                                                               if en else 'لا يوجد خبر في الأرشيف يغطي هذا بعد.')
            out.append('<li><span class="hyear">%s</span><div class="hbody"><span class="hname">%s</span>%s</div></li>'
                       % (year if en else year.translate(ARD_MAP), esc(name), links))
        out.append('</ul>')
        return ''.join(out)
    return (block('الأوسمة' if not en else 'Decorations', HONOURS) +
            block('الأدوار' if not en else 'Roles', ROLES))

def footer(L):
    return ('<footer class="site"><div class="inner"><div><span>%s</span></div>'
            '<div>%s</div></div></footer>' % (L['name'], L['foot_count'] % L['num'](NPOST)))

t0 = time.time()
os.makedirs(os.path.join(SITE, 'assets'), exist_ok=True)
os.makedirs(os.path.join(SITE, 'en'), exist_ok=True)
open(os.path.join(SITE, 'assets/style.css'), 'w', encoding='utf-8').write(CSS)

for code, L in LANG.items():
    en = (code == 'en')
    asset = '../assets/' if en else 'assets/'
    img_up = '../' if en else ''
    outdir = os.path.join(SITE, 'en') if en else SITE
    for pi, chunk in enumerate(pages):
        cards = []
        for k, p in enumerate(chunk):
            n = pi * PER + k
            name = 'post-%04d.html' % (n + 1)
            cards.append(
                '<article class="card"><a class="cover" href="%s"><img src="%s%s" alt="" loading="lazy"></a>'
                '<div class="body"><div class="row"><div class="date">%s</div><div class="count">%s</div></div>'
                '<p class="lead" dir="auto">%s</p><a class="more" href="%s">%s</a></div></article>'
                % (name, img_up, out_img(p['imgs'][0]), L['date'](p['d']),
                   ('' if p['videos'] else L['count_one'] % L['num'](len(p['imgs']))), esc(first_line(p['caption'])), name, L['open_post']))
        nav = []
        if pi > 0: nav.append('<a href="%s">%s</a>' % (os.path.basename(page_name(pi - 1)), L['prev']))
        lo, hi = max(0, pi - 3), min(len(pages) - 1, pi + 3)
        for j in range(lo, hi + 1):
            nav.append('<span class="cur">%s</span>' % L['num'](j + 1) if j == pi
                       else '<a href="%s">%s</a>' % (os.path.basename(page_name(j)), L['num'](j + 1)))
        if pi < len(pages) - 1: nav.append('<a href="%s">%s</a>' % (os.path.basename(page_name(pi + 1)), L['nxt']))
        here = os.path.basename(page_name(pi))
        hero = ('<div class="hero"><div class="wrap"><div class="kicker">%s</div><h1>%s</h1>'
                '<a class="cta" href="#grid">%s</a></div></div>' % (L['kicker'], L['h1'], L['cta'])) if pi == 0 else ''
        body = (topbar(L, here) + strip(L, en, 'all') + hero +
                '<div class="wrap"><div class="grid" id="grid">%s</div><div class="pager">%s</div></div>'
                % (''.join(cards), ''.join(nav)) + footer(L) + '</body></html>')
        open(os.path.join(outdir, here), 'w', encoding='utf-8').write(head(L, L['name'], asset) + body)

    for n, p in enumerate(posts):
        cap = ''.join('<p dir="auto">%s</p>' % esc(l) for l in p['caption'].split('\n') if l.strip())
        # no caption: render nothing rather than a placeholder
        imgs = ''.join('<img src="%s%s" alt="" loading="lazy">' % (img_up, out_img(m)) for m in p['imgs'])
        name = 'post-%04d.html' % (n + 1)
        if p['videos']:
            photos = ('<div class="photos">%s</div>'
                      '<p class="vlinkrow"><a class="vlink" href="%s" target="_blank" rel="noopener">%s</a></p>'
                      % (imgs, esc(p['link']), esc(L['video_link'])))
            count = ''
        else:
            photos = '<div class="photos">%s</div>' % imgs
            count = L['count_one'] % L['num'](len(p['imgs']))
        body = (topbar(L, name) + strip(L, en, '') + '<div class="wrap"><article class="post">'
                '<div class="meta"><div class="date">%s</div><div class="count">%s</div></div>'
                '<div class="cap">%s</div>%s'
                '<a class="back" href="index.html">%s</a></article></div>'
                % (L['date'](p['d']), count, cap, photos, L['back']) + footer(L))
        open(os.path.join(outdir, name), 'w', encoding='utf-8').write(
            head(L, first_line(p['caption'], 60) or L['date'](p['d']), asset) + body)

    for slug, title, label in (('about', L['about_title'], L['about']), ('honours', L['honours_title'], L['honours'])):
        here = slug + '.html'
        if slug == 'about':
            rows = ABOUT_EN if en else ABOUT_AR
            parts = []
            for h, paras in rows:
                if h: parts.append('<h2 class="h2">%s</h2>' % esc(h))
                parts.extend('<p>%s</p>' % esc(x) for x in paras)
            inner = ''.join(parts)
        else:
            inner = honours_html(L, en)
        body = (topbar(L, here) + strip(L, en, '') +
                '<div class="wrap"><article class="page"><h1>%s</h1>%s'
                '<a class="back" href="index.html">%s</a></article></div>' % (title, inner, L['back'])
                + footer(L))
        open(os.path.join(outdir, here), 'w', encoding='utf-8').write(head(L, title + ' · ' + L['name'], asset) + body)

    # section pages
    for slug, ar, eng, kws in SECTIONS:
        if slug == 'all': continue
        sel = [p for p in posts if matches(p, kws)]
        if not sel: continue
        spages = [sel[i:i+PER] for i in range(0, len(sel), PER)]
        for si, chunk in enumerate(spages):
            fname = 'section-%s.html' % slug if si == 0 else 'section-%s-%d.html' % (slug, si + 1)
            cards = []
            for k, p in enumerate(chunk):
                n = posts.index(p)
                nm = 'post-%04d.html' % (n + 1)
                cards.append(
                    '<article class="card"><a class="cover" href="%s"><img src="%s%s" alt="" loading="lazy"></a>'
                    '<div class="body"><div class="row"><div class="date">%s</div><div class="count">%s</div></div>'
                    '<p class="lead" dir="auto">%s</p><a class="more" href="%s">%s</a></div></article>'
                    % (nm, img_up, out_img(p['imgs'][0]), L['date'](p['d']),
                       ('' if p['videos'] else L['count_one'] % L['num'](len(p['imgs']))), esc(first_line(p['caption'])), nm, L['open_post']))
            nav = []
            for j in range(len(spages)):
                nm2 = 'section-%s.html' % slug if j == 0 else 'section-%s-%d.html' % (slug, j + 1)
                nav.append('<span class="cur">%s</span>' % L['num'](j + 1) if j == si
                           else '<a href="%s">%s</a>' % (nm2, L['num'](j + 1)))
            body = (topbar(L, fname) + strip(L, en, slug) +
                    '<div class="wrap"><div class="grid" id="grid">%s</div><div class="pager">%s</div></div>'
                    % (''.join(cards), ''.join(nav)) + footer(L))
            open(os.path.join(outdir, fname), 'w', encoding='utf-8').write(head(L, L['name'], asset) + body)

json.dump([{'n': i + 1, 'date': p['d'], 'caption': p['caption'], 'images': p['imgs'], 'videos': p['videos']}
           for i, p in enumerate(posts)],
          open(os.path.join(SITE, 'assets/posts.json'), 'w'), ensure_ascii=False)
print('built %d posts, %d pages x2 languages in %.1fs; total images %d'
      % (len(posts), len(pages), time.time() - t0, NIMG))
