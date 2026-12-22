#!/usr/bin/env python3
"""Builds the town pages, Top 5 pages, "The 25" page and the data-driven parts of the homepage.

Run from the repo root after changing data/spots.json, data/top5.json or data/unconfirmed.json:

    python3 scripts/build_pages.py

Writes best-food/*.html, top-5/*.html and the-25.html, fills the
<!-- build:name --> ... <!-- /build --> blocks in the hand-written pages listed in
FILL, and refreshes sitemap.xml. Everything is plain HTML so search engines can read
every restaurant name without running JavaScript.

data/top5.json is a list of:
    {"slug": "wings-south-jersey", "title": "Top 5 Wings in South Jersey",
     "intro": "...", "instagramCode": "DbwbA7NGpLY",
     "picks": [{"name": "Name as PJ wrote it", "location": "Town, NJ",
                "spot": "Exact name in spots.json", "note": "why it made the list"}, ...],
     "honorableMentions": [same shape as picks]}
Picks are listed first place first. "spot" is optional: with it the card shows the logo
and links to the review and map pin.

data/unconfirmed.json lists spots (exact names) nobody has confirmed are still open. Town
pages put them in their own "check before you go" section and never recommend them. Take
a name out once it is confirmed.
"""
import collections, datetime, html, json, math, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://travelingtastebuds.org'
MIN_SPOTS = 5          # a town needs this many spots to get its own page
STATES = ('NJ', 'PA')
FILL = ('index.html', 'merch.html', 'cornhole.html', 'get-on-the-map.html')
FORM = 'https://formspree.io/f/meqvrjrg'

# (name on the page, icon, /food-map?food= key, tags). First match wins on town pages.
FOODS = [
    ('Cheesesteaks', 'fa-hotdog', 'cheesesteaks', ('cheesesteaks',)),
    ('Pizza', 'fa-pizza-slice', 'pizza', ('pizza', 'tomato pie',)),
    ('Burgers', 'fa-burger', 'burgers', ('burgers',)),
    ('Sandwiches', 'fa-bread-slice', 'sandwiches', ('sandwiches', 'deli', 'roast beef', 'hot dogs', 'gyros',)),
    ('Breakfast & diners', 'fa-egg', 'breakfast', ('breakfast', 'brunch', 'diner', 'bagels', 'waffles',)),
    ('Seafood', 'fa-shrimp', 'seafood', ('seafood',)),
    ('Mexican', 'fa-pepper-hot', 'mexican', ('mexican', 'latin', 'tacos',)),
    ('Asian', 'fa-bowl-food', 'asian', ('sushi', 'hibachi', 'ramen', 'japanese', 'chinese', 'hot pot', 'indian', 'dumplings',)),
    ('Italian', 'fa-utensils', 'italian', ('italian',)),
    ('Coffee', 'fa-mug-saucer', 'coffee', ('coffee', 'cafe', 'tea',)),
    ('Sweets', 'fa-ice-cream', 'sweets', ('ice cream', 'dessert', 'cookies', 'donuts', 'fudge', 'bakery', 'shakes', 'acai bowls',)),
    ('Bars & wings', 'fa-beer-mug-empty', 'bars', ('bar', 'pub', 'wings', 'tavern', 'cocktails', 'drinks', 'distillery', 'gastropub', 'craft beer',)),
]
OTHER = ('More good eats', 'fa-utensils', None, ())

e = lambda s: html.escape(str(s or ''), quote=True)

def slug(name):
    s = str(name or '').lower().replace('&', ' and ')
    s = re.sub(r"['’]", '', s)
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')

def load(name):
    return json.load(open(os.path.join(ROOT, name), encoding='utf-8'))

def food_of(s):
    tags = {str(t).lower() for t in s.get('tags') or []}
    return next((f for f in FOODS if tags & set(f[3])), OTHER)

def logo(s):
    """The restaurant's own logo, or None when the spot only has the TTB placeholder."""
    img = s.get('logoImage') or ''
    return None if not img or 'ttbLogo' in img else img

def picture(s):
    img = logo(s)
    if img:
        return '<img src="%s" alt="" loading="lazy" width="58" height="58">' % e(img)
    return '<span class="t-ico"><i class="fas %s" aria-hidden="true"></i></span>' % food_of(s)[1]

# ---------- maps ----------
REGION = load('scripts/region-map.json')

def project(lat, lng):
    b = REGION['box']
    return ((lng - b['west']) * math.cos(math.radians(39.6)) * b['scale'], (b['north'] - lat) * b['scale'])

def on_region(s):
    x, y = project(s['lat'], s['lng'])
    return 0 < x < REGION['width'] and 0 < y < REGION['height']

def map_svg(dots, view, label, extra='', fit='xMidYMid slice'):
    return ('<svg viewBox="%s" preserveAspectRatio="%s" role="img" aria-label="%s">'
            '<path class="m-land" d="%s"/><path class="m-county" d="%s"/><path class="m-state" d="%s"/>%s%s</svg>') % (
        view, fit, e(label), REGION['land'], REGION['counties'], REGION['states'], dots, extra)

def dot(s, r, cls='m-dot', delay=None):
    x, y = project(s['lat'], s['lng'])
    return '<circle class="%s" cx="%.0f" cy="%.0f" r="%s"%s/>' % (
        cls, x, y, r, ' style="animation-delay:%.1fs"' % delay if delay is not None else '')

# ---------- cards ----------
def links(s, pin=None):
    out = []
    if s.get('tiktokId'):
        out.append('<a data-tiktok="{0}" href="https://www.tiktok.com/@travelingtastebuds/video/{0}" target="_blank" rel="noopener"><i class="fab fa-tiktok"></i> Watch the review</a>'.format(e(s['tiktokId'])))
    if re.fullmatch(r'[A-Za-z0-9_-]{5,40}', s.get('instagramCode') or ''):
        out.append('<a href="https://www.instagram.com/reel/%s/" target="_blank" rel="noopener"><i class="fab fa-instagram"></i> Instagram</a>' % e(s['instagramCode']))
    if re.fullmatch(r'[A-Za-z0-9_-]{11}', s.get('youtubeId') or ''):
        out.append('<a href="https://www.youtube.com/shorts/%s" target="_blank" rel="noopener"><i class="fab fa-youtube"></i> YouTube</a>' % e(s['youtubeId']))
    out.append('<a href="/food-map?spot=%s"><i class="fas fa-map-pin"></i> On the map</a>' % slug(pin or s['name']))
    return '<div class="t-links">%s</div>' % ''.join(out)

def card(s, badges=(), rank=None, note=None, pin=None, town=False):
    row = ''.join(badges)
    if float(s.get('rating') or 0) > 0:
        row = '<span class="t-badge">PJ gave it %g/10</span>' % float(s['rating']) + row
    text = note or s.get('snippet') or ''
    if town:
        text = '%s%s' % (s['location'], '. ' + text if text else '')
    return '<article class="t-card%s">%s%s<h3>%s</h3><p>%s</p>%s%s</article>\n' % (
        ' rank' if rank else '', '<span class="no">%d</span>' % rank if rank else '', picture(s), e(s['name']), e(text),
        '<div class="badge-row">%s</div>' % row if row else '', links(s, pin))

def signs(order, towns, limit=None):
    return ''.join('<a class="t-sign" href="/best-food/%s"><em>%d spots</em><b>%s</b><span>%s</span></a>\n' % (
        slug(k), len(towns[k]), e(k.split(',')[0]), 'New Jersey' if k.endswith('NJ') else 'Pennsylvania') for k in order[:limit])

def signup(count):
    """The email box used on the homepage, town pages and lists."""
    return '''<section class="t-band t-red" id="the-25"><div class="t-wrap t-sign-up">
    <div>
        <p class="t-note">free, no gatekeeping</p>
        <h2 class="t-h2">The 25 spots you have to try</h2>
        <p class="t-sub">%d places is a lot. This is the short list, pulled straight from PJ's own rankings. Drop your email and it opens right away, with a box to check off each one.</p>
        <form class="t-form t-inline" data-ttb-form action="%s" method="POST">
            <input type="hidden" name="_subject" value="Website: send me the 25">
            <input type="hidden" name="list" value="The 25">
            <input class="hp" type="text" name="_gotcha" tabindex="-1" autocomplete="off" aria-hidden="true">
            <input type="email" name="email" placeholder="you@email.com" aria-label="Your email" autocomplete="email" required>
            <button class="t-btn" type="submit">Get the 25</button>
            <p class="t-form-msg" role="status"></p>
        </form>
        <div class="t-done" hidden><b>You're in.</b><p>Here's your list. Bookmark it, it remembers what you've checked off.</p><p style="margin-top:16px"><a class="t-btn" href="/the-25">Open the 25</a></p></div>
        <p class="t-fine">New spots, events and merch drops now and then. Unsubscribe whenever by replying "stop".</p>
    </div>
    <!-- ticket -->
</div></section>
''' % (count, FORM)

# ---------- page shell ----------
def page(path, title, desc, crumbs, body, items=None, index=True):
    url = SITE + '/' + path
    ld = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": SITE + u} for i, (n, u) in enumerate(crumbs)]}]
    if items:
        ld.append({"@context": "https://schema.org", "@type": "ItemList", "name": title, "numberOfItems": len(items),
                   "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": s['name'],
                                        "url": SITE + '/food-map?spot=' + slug(s['name'])} for i, s in enumerate(items)]})
    out = SHELL.format(title=e(title), desc=e(desc), url=url, site=SITE, body=body,
                       robots='index, follow, max-image-preview:large' if index else 'noindex, follow',
                       jsonld=json.dumps(ld, ensure_ascii=False).replace('</', '<\\/'))
    full = os.path.join(ROOT, path + 'index.html' if path.endswith('/') else path + '.html')
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, 'w', encoding='utf-8').write(out)
    return url

SHELL = '''<!DOCTYPE html>
<html lang="en">

<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <meta name="description" content="{desc}">
    <link rel="canonical" href="{url}">
    <meta name="robots" content="{robots}">
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
    <link rel="stylesheet" href="/css/site.css">
    <link rel="icon" href="/favicon.ico" type="image/x-icon">
    <link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
    <link rel="manifest" href="/site.webmanifest">
    <meta name="theme-color" content="#0f2358">
    <meta property="og:type" content="website">
    <meta property="og:title" content="{title}">
    <meta property="og:description" content="{desc}">
    <meta property="og:image" content="{site}/ttb-og-image.png">
    <meta property="og:url" content="{url}">
    <meta property="og:site_name" content="Traveling Tastebuds">
    <meta name="twitter:card" content="summary_large_image">
    <script type="application/ld+json">{jsonld}</script>
</head>

<body class="t-page">
    <script src="/navbar-loader.js"></script>
{body}
    <div id="footer-container"></div>
    <script src="/js/site.js"></script>
</body>

</html>
'''

def miles(a, b):
    k = math.cos(math.radians(39.8))
    return 69 * math.hypot(a[0] - b[0], (a[1] - b[1]) * k)

def join(names):
    return names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' and ' + names[-1]

def main():
    spots, lists = load('data/spots.json'), load('data/top5.json')
    by_name = {s['name']: s for s in spots}
    unsure = set(load('data/unconfirmed.json'))
    for n in unsure - set(by_name):
        raise SystemExit('data/unconfirmed.json: "%s" is not in data/spots.json' % n)

    # Where each spot sits on PJ's lists: name -> [(rank, list)]
    ranked = collections.defaultdict(list)
    for L in lists:
        for i, p in enumerate(L['picks']):
            if p.get('spot'):
                if p['spot'] not in by_name:
                    raise SystemExit('data/top5.json: "%s" is not in data/spots.json' % p['spot'])
                ranked[p['spot']].append((i + 1, L))
    badge = lambda s: ['<a class="t-badge" href="/top-5/%s">#%d %s</a>' % (L['slug'], r, e(re.sub(r'^Top \d+ ', '', L['title']))) for r, L in sorted(ranked[s['name']], key=lambda x: x[0])]
    best = lambda s: (min([r for r, _ in ranked[s['name']]] or [99]), -float(s.get('rating') or 0), s['name'].lower())

    towns = collections.defaultdict(list)
    for s in spots:
        if (s.get('location') or '')[-2:] in STATES:
            towns[s['location']].append(s)
    towns = {k: v for k, v in towns.items() if len(v) >= MIN_SPOTS}
    order = sorted(towns, key=lambda k: (-len(towns[k]), k))
    middle = {k: (sorted(s['lat'] for s in v)[len(v) // 2], sorted(s['lng'] for s in v)[len(v) // 2]) for k, v in towns.items()}
    region = [s for s in spots if on_region(s)]
    urls = []
    band = signup(len(spots))

    # ----- town pages -----
    for k in order:
        town, st = k.split(',')[0], k[-2:]
        sure = sorted((s for s in towns[k] if s['name'] not in unsure), key=best)
        maybe = sorted((s for s in towns[k] if s['name'] in unsure), key=best)
        groups = collections.OrderedDict()
        for f in FOODS + [OTHER]:
            hit = [s for s in sure if food_of(s) is f]
            if len(hit) > 1 and f is not OTHER:
                groups[f] = hit
            else:
                groups.setdefault(OTHER, []).extend(hit)
        groups.move_to_end(OTHER)
        ordered = sorted((f for f in groups if groups[f]), key=lambda f: (f is OTHER, -len(groups[f])))

        n = len(towns[k])
        tops = [(r, L, s) for s in sure for r, L in ranked[s['name']]]
        intro = "PJ has eaten at %d places in %s." % (n, town)
        if tops:
            r, L, s = min(tops, key=lambda t: t[0])
            intro += " %s is #%d on his %s." % (s['name'], r, L['title'])
        if all(s.get('tiktokId') or s.get('instagramCode') for s in towns[k]):
            intro += " Every one has a video, so you can see the food before you drive."
        title = 'Best Food in %s, %s: %d Spots PJ Has Tried | Traveling Tastebuds' % (town, st, n)
        desc = 'Where to eat in %s, %s: %d places PJ of Traveling Tastebuds has been to, including %s. Watch each review and find it on the map.' % (town, st, n, join([s['name'] for s in sure[:3]]))

        x, y = project(*middle[k])
        W, H, view = REGION['width'], REGION['height'], 300
        svg = ''
        if 0 < x < W and 0 < y < H:
            here = {s['name'] for s in towns[k]}
            svg = '<div class="t-town-map">%s</div>' % map_svg(
                ''.join(dot(s, 3, 'm-dim') for s in region if s['name'] not in here) + ''.join(dot(s, 6) for s in towns[k] if on_region(s)),
                '%.0f %.0f %d %d' % (x - view / 2, y - view / 2, view, view), 'Map of the %s spots' % town)
        body = '''<section class="t-town-hero%s"><div>
        <p class="t-crumb"><a href="/best-food/">All towns</a></p>
        <h1>Best food in %s, %s</h1>
        <p class="t-sub">%s</p>
        <div class="t-btns"><a class="t-btn" href="/food-map?q=%s"><i class="fas fa-map-location-dot"></i> See them on the map</a></div>
    </div>%s</section>
    <main class="t-band"><div class="t-wrap">
''' % ('' if svg else ' solo', e(town), st, e(intro), e(town.lower().replace(' ', '+')), svg)
        for f in ordered:
            body += '<section class="t-group"><div><h2>%s</h2><p>%d in %s</p></div><div class="t-cards">\n%s</div></section>\n' % (
                e(f[0] if len(ordered) > 1 else 'The spots'), len(groups[f]), e(town), ''.join(card(s, badge(s)) for s in groups[f]))
        if maybe:
            body += '<section class="t-group"><div><h2>Check before you go</h2><p>PJ has been here, but we haven\'t confirmed current hours. Call first.</p></div><div class="t-cards">\n%s</div></section>\n' % ''.join(card(s) for s in maybe)
        near = sorted((j for j in order if j != k), key=lambda j: miles(middle[k], middle[j]))[:6]
        body += '</div></main>\n' + band
        body += '<section class="t-band"><div class="t-wrap"><h2 class="t-h2">Next exits</h2><div class="t-signs">\n%s</div><p><a class="t-more" href="/best-food/">Every town</a></p>' % signs(near, towns)
        body += '<p class="t-sub">Did we miss a %s spot? <a href="/get-on-the-map">Tell PJ where to go next</a>.</p></div></section>\n' % e(town)
        urls.append(page('best-food/' + slug(k), title, desc, [('Home', '/'), ('Best Food by Town', '/best-food/'), (town, '/best-food/' + slug(k))], body, sure))

    # ----- Top 5 pages -----
    def list_card(p, rank=None):
        if not p.get('spot'):
            return card({'name': p['name'], 'location': p.get('location', '')}, rank=rank, note=p.get('note'), town=True)
        s = by_name[p['spot']]
        return card(dict(s, name=p.get('name') or s['name'], location=p.get('location') or s['location']), rank=rank,
                    note=p.get('note') or s.get('snippet'), pin=s['name'], town=True)

    for L in lists:
        path = 'top-5/' + L['slug']
        body = '<section class="t-band t-navy"><div class="t-wrap"><p class="t-crumb"><a href="/best-food/#top5">All of PJ\'s lists</a></p><h1 class="t-h2" style="font-size:clamp(52px,7.4vw,104px)">%s</h1><p class="t-sub">%s</p></div></section>\n' % (e(L['title']), e(L.get('intro') or "PJ's ranking."))
        body += '<main class="t-band"><div class="t-wrap" style="max-width:820px"><div class="t-cards" style="grid-template-columns:minmax(0,1fr)">\n' + ''.join(list_card(p, i + 1) for i, p in enumerate(L['picks'])) + '</div>\n'
        if L.get('honorableMentions'):
            body += '<h2 class="t-h2" style="font-size:44px;margin:44px 0 18px">Honorable mentions</h2><div class="t-cards" style="grid-template-columns:minmax(0,1fr)">\n' + ''.join(list_card(p) for p in L['honorableMentions']) + '</div>\n'
        if L.get('instagramCode'):
            body += '<p><a class="t-more" href="https://www.instagram.com/p/%s/" target="_blank" rel="noopener">Disagree? Tell PJ on the original post</a></p>\n' % e(L['instagramCode'])
        body += '</div></main>\n' + band
        body += '<section class="t-band"><div class="t-wrap"><h2 class="t-h2">More lists</h2><div class="t-chips">%s</div></div></section>\n' % ''.join(
            '<a href="/top-5/%s">%s</a>' % (o['slug'], e(o['title'])) for o in lists if o is not L)
        urls.append(page(path, L['title'] + ' | Traveling Tastebuds', '%s, ranked by PJ of Traveling Tastebuds: %s.' % (L['title'], ', '.join(p['name'] for p in L['picks'])),
                         [('Home', '/'), ("PJ's lists", '/best-food/'), (L['title'], '/' + path)], body, [{'name': p.get('spot') or p['name']} for p in L['picks']]))

    # ----- all towns + lists -----
    rank_rows = ''.join('<a href="/top-5/%s"><b>%s</b><span>#1: %s, %s</span><i class="fas fa-arrow-right" aria-hidden="true"></i></a>\n' % (
        L['slug'], e(L['title']), e(L['picks'][0]['name']), e(L['picks'][0]['location'].split(',')[0])) for L in lists)
    body = '<section class="t-band t-navy"><div class="t-wrap"><h1 class="t-h2" style="font-size:clamp(52px,7.4vw,104px)">Pick an exit</h1><p class="t-sub">%d towns where PJ has tried %d spots or more, and every ranking he has made. The other spots are on the <a href="/food-map" style="color:inherit">food map</a>.</p></div></section>\n' % (len(order), MIN_SPOTS)
    body += '<main class="t-band"><div class="t-wrap"><h2 class="t-h2">Best food by town</h2><div class="t-signs">\n%s</div></div></main>\n' % signs(order, towns)
    body += '<section class="t-band t-deep" id="top5"><div class="t-wrap"><h2 class="t-h2">PJ\'s rankings</h2><div class="t-ranks">\n%s</div></div></section>\n' % rank_rows + band
    urls.insert(0, page('best-food/', 'Best Food by Town in South Jersey & Philly | Traveling Tastebuds',
                        'Pick a town and see where PJ of Traveling Tastebuds has eaten: %s and more, plus his Top 5 lists.' % ', '.join(k.split(',')[0] for k in order[:6]),
                        [('Home', '/'), ('Best Food by Town', '/best-food/')], body))

    # ----- the 25: PJ's #1s, then his #2s, and so on across every list -----
    picks, seen = [], set()
    for r in range(max(len(L['picks']) for L in lists)):
        for L in lists:
            if r < len(L['picks']) and len(picks) < 25:
                p = L['picks'][r]
                if p.get('spot') and p['spot'] not in seen and p['spot'] not in unsure:
                    seen.add(p['spot']); picks.append((p, L, r + 1))
    rows = ''.join('<li><label><input type="checkbox" data-spot="%s"><b>%s</b><span>%s. #%d on %s%s</span></label><a href="/food-map?spot=%s">Map</a></li>\n' % (
        slug(p['spot']), e(p['name']), e(p['location']), r, e(L['title']), '. ' + e(p['note']) if p.get('note') else '', slug(p['spot'])) for p, L, r in picks)
    body = '<section class="t-band t-red"><div class="t-wrap"><p class="t-note">your checklist</p><h1 class="t-h2" style="font-size:clamp(52px,7.4vw,104px)">The 25 spots you have to try</h1><p class="t-sub">Every one is from PJ\'s own Top 5 lists, starting with his number ones. <strong id="eaten">0 of 25 eaten.</strong></p></div></section>\n'
    body += '<main class="t-band"><div class="t-wrap"><ul class="t-check">\n%s</ul><p class="t-sub" style="margin-top:28px!important">Hours change, so check before you drive. When you hit one, tag <a href="https://www.instagram.com/the.traveling.tastebuds/">@the.traveling.tastebuds</a>.</p></div></main>\n' % rows
    body += '''<script>
(function () {
    var boxes = document.querySelectorAll('[data-spot]'), out = document.getElementById('eaten'), saved = {};
    try { saved = JSON.parse(localStorage.getItem('ttb25')) || {}; } catch (e) { /* private mode */ }
    function show() { out.textContent = document.querySelectorAll('[data-spot]:checked').length + ' of ' + boxes.length + ' eaten.'; }
    boxes.forEach(function (b) {
        b.checked = !!saved[b.dataset.spot];
        b.addEventListener('change', function () {
            saved[b.dataset.spot] = b.checked;
            try { localStorage.setItem('ttb25', JSON.stringify(saved)); } catch (e) { /* private mode */ }
            show();
        });
    });
    show();
})();
</script>
'''
    page('the-25', 'The 25 Spots You Have to Try | Traveling Tastebuds', "PJ's 25 must-try spots in South Jersey, Philly and the Shore.", [('Home', '/')], body, index=False)

    # ----- homepage + other hand-written pages -----
    center = project(39.75, -75.05)
    dots = ''.join(dot(s, 5.5, delay=math.dist(project(s['lat'], s['lng']), center) / 420) for s in region)
    labels = ''
    for k, dx, dy, anchor in [('Philadelphia, PA', -14, -18, 'end'), ('Cherry Hill, NJ', 26, -26, 'start'), ('Medford, NJ', 14, 6, 'start'), ('Glassboro, NJ', 16, 22, 'start'),
                              ('Swedesboro, NJ', -14, 4, 'end'), ('Ocean City, NJ', 14, 10, 'start'), ('Sea Isle City, NJ', 14, 10, 'start'), ('Wildwood, NJ', 16, 4, 'start'),
                              ('Cape May, NJ', -14, 18, 'end'), ('Beach Haven, NJ', 14, 8, 'start')]:
        if k in towns:
            x, y = project(*middle[k])
            labels += '<a class="m-label" href="/best-food/%s"><text x="%.0f" y="%.0f" text-anchor="%s">%s</text></a>' % (slug(k), x + dx, y + dy, anchor, e(k.split(',')[0]))
    count = {f[2]: sum(1 for s in spots if {str(t).lower() for t in s.get('tags') or []} & set(f[3])) for f in FOODS}
    tiles = ''.join('<a class="pic" href="/food-map?food=%s"><img src="/Images/site/%s.jpg" alt="%s" loading="lazy"><b>%s</b><span>%d spots</span></a>\n' % (key, img, e(alt), name, count[key]) for key, name, img, alt in (
        ('burgers', 'Burgers', 'heemos', "Two smash burgers with fries and onion rings at Heemo's"),
        ('pizza', 'Pizza', 'food-pizza', 'Whole pizza with olives and peppers on a wooden board'),
        ('cheesesteaks', 'Cheesesteaks', 'food-cheesesteak', 'Cheesesteak with melted cheese on a toasted roll'),
        ('bars', 'Bars &amp; Wings', 'food-wings', 'Plate of buffalo wings'),
        ('breakfast', 'Breakfast', 'food-breakfast', 'Waffles with strawberries and powdered sugar on a wooden board'),
        ('italian', 'Italian', 'food-italian', 'Toasted sandwich with red sauce and melted mozzarella'),
        ('seafood', 'Seafood', 'food-seafood', 'Mussels in red sauce at Bar Tacconelli'),
        ('mexican', 'Mexican', 'food-tacos', 'Tacos with red onion and pickled peppers'),
        ('sweets', 'Sweets', 'jersey-diner', 'Stacked waffle dessert with strawberries and whipped cream at the Jersey Diner'),
        ('coffee', 'Coffee', 'food-coffee', 'Coffee topped with caramel foam')))
    latest = sorted((s for s in spots if re.fullmatch(r'\d{15,22}', s.get('tiktokId') or '')), key=lambda s: -int(s['tiktokId']))[:10]  # TikTok ids go up over time
    blocks = {
        'spot-count': str(len(spots)),
        'map': map_svg(dots, '40 90 960 880', 'Map of South Jersey, Philadelphia and the Shore with a dot for every spot PJ has reviewed', '<text class="m-sea" x="800" y="655">the ocean</text>' + labels),
        'cravings': tiles,
        'signs': signs(order, towns, 12),
        'town-total': str(len(order)),
        'ranks': rank_rows,
        'latest': ''.join('<a class="t-vid" data-tiktok="{0}" href="https://www.tiktok.com/@travelingtastebuds/video/{0}" target="_blank" rel="noopener"><div><img src="{1}" alt="" loading="lazy"></div><p><b>{2}</b>{3}</p></a>\n'.format(
            e(s['tiktokId']), e(s.get('logoImage') or '/Images/ttbLogo.png'), e(s['name']), e(s['location'])) for s in latest),
        'signup': band.replace('<!-- ticket -->', '<div class="t-ticket"><h3>The first few</h3><ol>%s</ol><p>+ %d more</p></div>' % (
            ''.join('<li>%s <span>%s</span></li>' % (e(p['name']), e(p['location'].split(',')[0])) for p, _, _ in picks[:5]), len(picks) - 5)),
    }
    for name in FILL:
        full = os.path.join(ROOT, name)
        if not os.path.exists(full):
            continue
        x = open(full, encoding='utf-8').read()
        def fill(m):
            return '<!-- build:%s -->%s<!-- /build -->' % (m.group(1), blocks[m.group(1)])
        open(full, 'w', encoding='utf-8').write(re.sub(r'<!-- build:([\w-]+) -->.*?<!-- /build -->', fill, x, flags=re.S))

    # ----- sitemap: keep hand-written entries, replace generated ones -----
    sm = os.path.join(ROOT, 'sitemap.xml')
    x = open(sm, encoding='utf-8').read()
    x = re.sub(r'\s*<url>\s*<loc>%s/(best-food|top-5)/[^<]*</loc>.*?</url>' % re.escape(SITE), '', x, flags=re.S)
    today = datetime.date.today().isoformat()
    add = ''.join('\n    <url>\n        <loc>%s</loc>\n        <lastmod>%s</lastmod>\n        <changefreq>weekly</changefreq>\n        <priority>0.7</priority>\n    </url>' % (u, today) for u in urls)
    open(sm, 'w', encoding='utf-8').write(x.replace('\n</urlset>', add + '\n</urlset>'))
    print('built', len(order), 'town pages,', len(lists), 'top 5 pages, the 25:', ', '.join(p['name'] for p, _, _ in picks))

if __name__ == '__main__':
    main()
