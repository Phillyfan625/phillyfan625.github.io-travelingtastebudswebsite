#!/usr/bin/env python3
"""Builds the town pages, Top 5 pages, "The 25" page and the data-driven parts of the homepage.

Run from the repo root after changing data/spots.json, data/top5.json or data/unconfirmed.json:

    python3 scripts/build_pages.py

Writes best-food/*.html, top-5/*.html, spots/*.html (one per restaurant), the-25.html,
where-should-i-eat.html, been-there.html, vote.html, results.html, events.html,
day-trips/*.html and data/picks.json (the small copy of
the spots that js/eat.js reads), fills the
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

data/addresses.json is {exact name: street address}. A spot without one just shows its town.

data/polls.json is the list of weekly votes. The page shows the newest one whose "starts"
date has passed. Give every poll a new "id"; votes are counted by the API (api/server.js).

data/results.json holds the view counts on /results, copied by hand from the apps' own
stats. Update "checked" whenever the numbers change. A platform at 0 was not tracked.
data/day-trips.json has one day trip per page under /day-trips/. Every "spot" is an exact
name in spots.json, and none of them can be in unconfirmed.json.
data/reels.json is the video carousel on the homepage, in order. "clip" is the name of a
short silent mp4 and a matching jpg (its first frame) in Images/clips/, 432x768 and under
half a megabyte. The spot needs a "tiktokId", which is what plays when somebody taps it.
data/events.json lists the events on /events, soonest first. An event disappears from the
page by itself the day after "ends". Leave "status" on until there is a real ticket link.
"""
import collections, datetime, html, json, math, os, re, urllib.parse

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
    title = '<a href="/spots/%s">%s</a>' % (slug(pin or s['name']), e(s['name'])) if s.get('lat') else e(s['name'])
    return '<article class="t-card%s">%s%s<h3>%s</h3><p>%s</p>%s%s</article>\n' % (
        ' rank' if rank else '', '<span class="no">%d</span>' % rank if rank else '', picture(s), title, e(text),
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
def page(path, title, desc, crumbs, body, items=None, index=True, extra=None):
    url = SITE + '/' + path
    ld = [{"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": SITE + u} for i, (n, u) in enumerate(crumbs)]}]
    if items:
        ld.append({"@context": "https://schema.org", "@type": "ItemList", "name": title, "numberOfItems": len(items),
                   "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": s['name'],
                                        "url": SITE + '/food-map?spot=' + slug(s['name'])} for i, s in enumerate(items)]})
    if extra:
        ld.append(extra)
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

# ---------- picker, vote and restaurant pages ----------
def chips(name, options):
    return ''.join('<label><input type="radio" name="%s" value="%s"%s><span>%s</span></label>' % (name, v, ' checked' if i == 0 else '', t) for i, (v, t) in enumerate(options))

def picker(towns, middle, heading='h2'):
    foods = [('', 'Anything')] + [(f[2], e(f[0])) for f in FOODS]
    starts = ''.join('<option value="%.4f,%.4f">%s</option>' % (*middle[k], e(k)) for k in sorted(towns))
    return '''<section class="t-band t-navy" id="pick"><div class="t-wrap t-pick" data-picker>
    <form>
        <p class="t-note">can't decide?</p>
        <%s class="t-h2">Where should I eat?</%s>
        <fieldset><legend>I'm craving</legend><div class="t-opts">%s</div></fieldset>
        <label class="t-start">Starting from<select name="from"><option value="">Anywhere in Jersey or Philly</option><option value="me">Where I am right now</option>%s</select></label>
        <fieldset data-far hidden><legend>I'll go</legend><div class="t-opts">%s</div></fieldset>
        <button class="t-btn" type="submit">Pick my spot</button>
    </form>
    <div class="t-reel" aria-live="polite"><p class="t-reel-name">Is this the best?</p><div class="t-reel-info"><p>Hit the button and let's find out.</p></div></div>
</div></section>
''' % (heading, heading, chips('food', foods), starts, chips('far', [('10', '10 miles'), ('25', '25 miles'), ('50', '50 miles')]))

VOTE = '''<section class="t-band t-white" id="vote"><div class="t-wrap t-poll" data-poll>
    <div>
        <p class="t-note">you pick, I drive</p>
        <h2 class="t-h2">Where am I going next?</h2>
        <p class="t-sub">New vote every week. The winner turns into a video.</p>
    </div>
    <div><p class="t-poll-q">Loading this week's vote...</p><div class="t-poll-opts"></div><p class="t-poll-msg" role="status"></p></div>
</div></section>
'''

def spot_page(s, spots, towns, ranked, unsure, street):
    # Everything about one restaurant. Only pages with a video and a confirmed spot go to Google.
    me, town, st = slug(s['name']), s['location'].split(',')[0], s['location'][-2:]
    food, video, sure = food_of(s), has_video(s), s['name'] not in unsure
    where = '%s, %s' % (street, s['location']) if street else s['location']
    go = 'https://www.google.com/maps/dir/?api=1&destination=' + urllib.parse.quote('%s, %s' % (s['name'], where))
    buttons = ''
    if s.get('tiktokId'):
        buttons = '<a class="t-btn" data-tiktok="{0}" href="https://www.tiktok.com/@travelingtastebuds/video/{0}" target="_blank" rel="noopener"><i class="fab fa-tiktok"></i> Watch the review</a>'.format(e(s['tiktokId']))
    elif s.get('instagramCode'):
        buttons = '<a class="t-btn" href="https://www.instagram.com/reel/%s/" target="_blank" rel="noopener"><i class="fab fa-instagram"></i> Watch the review</a>' % e(s['instagramCode'])
    elif s.get('youtubeId'):
        buttons = '<a class="t-btn" href="https://www.youtube.com/shorts/%s" target="_blank" rel="noopener"><i class="fab fa-youtube"></i> Watch the review</a>' % e(s['youtubeId'])
    buttons += '<a class="t-btn t-btn-2" href="%s" target="_blank" rel="noopener"><i class="fas fa-diamond-turn-right"></i> Directions</a>' % e(go)
    badges = ''.join('<a class="t-badge" href="/top-5/%s">#%d %s</a>' % (L['slug'], r, e(re.sub(r'^Top \d+ ', '', L['title']))) for r, L in sorted(ranked[s['name']], key=lambda x: x[0]))
    if float(s.get('rating') or 0) > 0:
        badges = '<span class="t-badge">PJ gave it %g/10</span>' % float(s['rating']) + badges
    pin = ''
    if on_region(s):
        x, y = project(s['lat'], s['lng'])
        pin = ('<div class="t-town-map"><svg viewBox="%.0f %.0f 300 300" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Map showing %s in %s">'
               '<image href="/Images/region-map.svg" width="%d" height="%d"/><circle class="m-ring" cx="%.0f" cy="%.0f" r="17"/><circle class="m-dot" cx="%.0f" cy="%.0f" r="8"/>'
               '<g class="m-label"><text x="%.0f" y="%.0f" text-anchor="middle">%s</text></g></svg></div>') % (
            x - 150, y - 150, e(s['name']), e(town), REGION['width'], REGION['height'], x, y, x, y, x, y + 42, e(town))
    crumb = '<a href="/best-food/%s">Best food in %s</a>' % (slug(s['location']), e(town)) if s['location'] in towns else '<a href="/food-map">Food map</a>'
    warn = '' if sure else '<p class="t-warn"><b>Check before you go.</b> PJ has been here, but we haven\'t confirmed it\'s still open.</p>'
    facts = [('Where', e(where))]
    if s.get('tags'):
        facts.append(('Food', e(', '.join(str(t) for t in s['tags'] if t not in ('shore', 'philly')).capitalize().replace('Bbq', 'BBQ').replace('bbq', 'BBQ'))))
    near = sorted((o for o in spots if o is not s and o['name'] not in unsure), key=lambda o: miles((s['lat'], s['lng']), (o['lat'], o['lng'])))[:30]
    near = [o for o in near if miles((s['lat'], s['lng']), (o['lat'], o['lng'])) < 25]
    same = [o for o in near if food_of(o) is food and food is not OTHER][:3]
    pick = same + [o for o in near if o not in same][:6 - len(same)]
    body = '''<section class="t-town-hero%s"><div>
        <p class="t-crumb">%s</p>
        <h1>%s</h1>
        <p class="t-sub">%s</p>
        %s<div class="t-btns">%s</div>
        <button class="t-been" type="button" data-been="%s" aria-pressed="false"><i class="fas fa-check" aria-hidden="true"></i> <span>I've been here</span></button>
    </div>%s</section>
    <main class="t-band"><div class="t-wrap">%s
        <dl class="t-facts">%s</dl>
        <p class="t-links"><a href="/food-map?spot=%s"><i class="fas fa-map-pin"></i> See it on the food map</a><a href="/get-on-the-map"><i class="fas fa-pen"></i> Is this your place? Fix the listing</a></p>
''' % ('' if pin else ' solo', crumb, e(s['name']), e(s.get('snippet') or 'One of the places PJ has eaten in %s.' % town),
       '<div class="badge-row">%s</div>' % badges if badges else '', buttons, me, pin, warn,
       ''.join('<div><dt>%s</dt><dd>%s</dd></div>' % f for f in facts), me)
    if pick:
        body += '<h2 class="t-h2 t-near">While you\'re over there</h2><div class="t-cards">\n%s</div>\n' % ''.join(card(o, town=True) for o in pick)
    body += '</div></main>\n<script src="/js/eat.js"></script>\n'
    title = '%s, %s: %s | Traveling Tastebuds' % (s['name'], s['location'], "PJ's Review" if video else 'On the Food Map')
    desc = '%s in %s. %s' % (s['name'], where, 'Watch PJ of Traveling Tastebuds try it, get directions and see what else is close by.' if video else "It's on PJ's Traveling Tastebuds food map. Get directions and see what else is close by.")
    address = {"@type": "PostalAddress", "addressLocality": town, "addressRegion": st, "addressCountry": "US"}
    if street:
        address["streetAddress"] = street
    url = page('spots/' + me, title, desc, [('Home', '/'), ('Food Map', '/food-map'), (s['name'], '/spots/' + me)], body, index=video and sure, extra={
        "@context": "https://schema.org", "@type": "FoodEstablishment", "name": s['name'], "address": address,
        "geo": {"@type": "GeoCoordinates", "latitude": s['lat'], "longitude": s['lng']}})
    return url if video and sure else None

def has_video(s):
    return bool(s.get('tiktokId') or s.get('instagramCode') or s.get('youtubeId'))

def directions(*stops):
    """Google Maps link through every (spot, street) in order. With one, just directions to it."""
    at = [urllib.parse.quote(', '.join(x for x in (s['name'], street, s['location']) if x)) for s, street in stops]
    url = 'https://www.google.com/maps/dir/?api=1&destination=' + at[-1]
    if len(at) > 1:
        url += '&origin=' + at[0]
    if len(at) > 2:
        url += '&waypoints=' + '%7C'.join(at[1:-1])
    return url

def short(n):
    if n >= 1000000:
        return '%d.%dM' % (n // 1000000, n // 100000 % 10)
    return '%dK' % (n // 1000) if n >= 1000 else str(n)

PLATFORMS = (('tiktok', 'TikTok'), ('instagram', 'Instagram'), ('facebook', 'Facebook'))

def stories_html(data):
    """What owners said afterwards. Only approved stories belong in data/stories.json (the repo is public).
    Set TTB_STORIES to a file outside the repo to preview ones that still need an OK; those carry an "ask" and get a stamp."""
    ask = lambda x: '<p class="t-ask">Preview only. %s.</p>' % e(x['ask']) if x.get('ask') else ''
    out = ''
    m = data.get('model')
    if m:
        out += '''<section class="t-band" id="on-camera"><div class="t-wrap t-model">
    <div>
        <h2 class="t-h2">%s</h2>
        <p class="t-sub">%s</p>
    </div>
    <div>
        <h3>%s</h3>
        <p class="t-saw"><b>%s</b> views</p>
        <p>%s</p>
        %s
    </div>
</div></section>
''' % (e(m['title']), e(m['text']), e(m['name']), short(m['views']), e(m['story']), ask(m))
    f = data.get('feature')
    if f:
        out += '''<section class="t-split t-navy t-story">
    <img src="%s" alt="%s">
    <div>
        <h2 class="t-h2">%s</h2>
        <p class="t-sub">%s</p>
        <dl>%s</dl>
        <p class="t-win">%s</p>%s
    </div>
</section>
''' % (e(f['photo']), e(f['alt']), e(f['title']), e(f['text']),
       ''.join('<div><dt>%s</dt><dd>%s</dd></div>' % (e(label), e(n)) for n, label in f['numbers']), e(f['win']), ask(f))
    if data['stories']:
        items = ''
        for s in data['stories']:
            said = '<blockquote>\u201c%s\u201d</blockquote>' % e(s['quote']) if s.get('quote') else '<p class="t-claim">%s</p>' % e(s['claim'])
            items += '<li>%s%s<p class="t-who"><b>%s</b>%s</p>%s%s</li>\n' % (
                said, '<p>%s</p>' % e(s['note']) if s.get('note') else '', e(s['name']),
                e('. '.join(x for x in (s.get('by'), s['town'], s['when']) if x)),
                '<p class="t-saw"><b>%s</b> views</p>' % short(s['views']) if s.get('views') else '', ask(s))
        out += '''<section class="t-band" id="owners"><div class="t-wrap">
    <h2 class="t-h2">Then the owners write back</h2>
    <p class="t-sub">Views are nice. This is the part they care about.</p>
    <ul class="t-said">
%s    </ul>
    <p class="t-fine">Owners' own words, used with their OK. Views are TikTok, Instagram and Facebook where I have them, counted %s. Every place is different, so I can't promise you a line out the door.</p>
</div></section>
''' % (items, e(data['checked']))
    return out

def alltime_html(data):
    """The biggest restaurant videos ever, one video per place (TikTok + Instagram copies of the same video)."""
    videos = sorted(data.get('allTime', []), key=lambda v: -(v['tiktok'] + v['instagram']))
    if not videos:
        return ''
    top = videos[0]['tiktok'] + videos[0]['instagram']
    rows = ''
    for v in videos:
        n = v['tiktok'] + v['instagram']
        parts = [(k, name, v[k]) for k, name in PLATFORMS[:2] if v[k]]
        rows += ('<li><div class="t-res-name"><b>%s</b><span>%s. %s</span></div><div class="t-res-num"><b>%s</b><span>views</span></div>'
                 '<div class="t-res-bar" style="width:%.1f%%" aria-hidden="true">%s</div><p>%s</p></li>\n') % (
            e(v['name']), e(v['town']), e(v['when']), short(n), 100 * n / top,
            ''.join('<i class="%s" style="flex:%d"></i>' % (k, x) for k, _, x in parts),
            ''.join('<span>%s %s</span>' % (name, short(x)) for _, name, x in parts))
    return '''    <h2 class="t-h2" id="all-time" style="margin-top:72px">The biggest ones ever</h2>
    <p class="t-sub">Six years of restaurant reviews. These are the ones that got away from me.</p>
    <ol class="t-res">
%s    </ol>
    <p class="t-fine">Lifetime TikTok and Instagram views as of July 2026, one video per place.</p>
''' % rows

def results_page(data, by_name, stories):
    """Proof for restaurant owners: real view counts, then a form."""
    total = lambda v: sum(v[k] for k, _ in PLATFORMS)
    videos = sorted(data['videos'], key=total, reverse=True)
    top = total(videos[0])
    rows = ''
    for v in videos:
        s = by_name.get(v['spot'])
        if not s:
            raise SystemExit('data/results.json: "%s" is not in data/spots.json' % v['spot'])
        parts = [(k, n, v[k]) for k, n in PLATFORMS if v[k]]
        rows += ('<li><div class="t-res-name"><b>%s</b><span>%s. %s</span></div><div class="t-res-num"><b>%s</b><span>views</span></div>'
                 '<div class="t-res-bar" style="width:%.1f%%" aria-hidden="true">%s</div>'
                 '<p>%s<span>Shared %s times</span></p>%s</li>\n') % (
            e(s['name']), e(s['location']), e(v['posted']), short(total(v)), 100 * total(v) / top,
            ''.join('<i class="%s" style="flex:%d" title="%s: %s views"></i>' % (k, x, n, format(x, ',')) for k, n, x in parts),
            ''.join('<span>%s %s</span>' % (n, short(x)) for _, n, x in parts), format(v['shares'], ','),
            '<a data-tiktok="{0}" href="https://www.tiktok.com/@travelingtastebuds/video/{0}" target="_blank" rel="noopener">Watch it<span class="t-sr"> ({1})</span></a>'.format(e(s['tiktokId']), e(s['name'])) if s.get('tiktokId') else '')
    whole = sum(map(total, videos))
    body = '''<header class="t-split t-navy">
    <div>
        <p class="t-note">for restaurant owners</p>
        <h1 class="t-h2" style="font-size:clamp(56px,7.4vw,108px);line-height:.88">I eat there. People see it.</h1>
        <p class="t-sub">Ten of my 2026 reviews, %s views between them. One video per place, and you can watch every one of them.</p>
        <div class="t-btns"><a class="t-btn" href="#book">Book a shoot</a><a class="t-btn t-btn-2" href="#numbers">See the numbers</a></div>
    </div>
    <img src="/Images/site/luongo.jpg" style="object-position:top" alt="PJ with a tray of barbecue and sides at Luongo Barbecue">
</header>
<section class="t-band t-white"><div class="t-wrap"><dl class="t-big">
    <div><dt>views on Instagram and Facebook in 2026</dt><dd>%s</dd></div>%s
</dl></div></section>
%s<section class="t-band t-deep" id="numbers"><div class="t-wrap">
    <h2 class="t-h2">What one review can do</h2>
    <p class="t-sub">My ten most-watched reviews since July, each one a single video about a single place.</p>
    <p class="t-res-key">%s</p>
    <ol class="t-res">
%s    </ol>
    <p class="t-fine">Counted %s, from the stats inside each app, rounded down. Shares are TikTok and Instagram. Grubr went up before I was tracking Facebook, so its Facebook views aren't in there. Every place is different, so I can't promise you a number.</p>
%s</div></section>
<section class="t-band" id="book"><div class="t-wrap t-sign-up" style="align-items:start">
    <div>
        <h2 class="t-h2">Want your place up there?</h2>
        <p class="t-sub">Tell me about it. I'll get back to you about dates and what to film.</p>
        <form class="t-form" style="margin-top:26px" data-ttb-form action="%s" method="POST">
            <input type="hidden" name="_subject" value="Website: book a shoot">
            <input class="hp" type="text" name="_gotcha" tabindex="-1" autocomplete="off" aria-hidden="true">
            <label>Restaurant<input type="text" name="restaurant" autocomplete="organization" required></label>
            <label>Town<input type="text" name="town" placeholder="Glassboro, NJ" required></label>
            <label>Package<select name="package"><option>Not sure yet</option><option>Main Course: 1 reel + 10 photos</option><option>All the Fixins: 2 videos, 2 stories + 10 photos</option><option>Something every month</option></select></label>
            <label>What do you want people to know about?<textarea name="message" placeholder="A new menu, a slow Tuesday, the sandwich nobody orders but should"></textarea></label>
            <label>Your name<input type="text" name="name" autocomplete="name" required></label>
            <label>Email<input type="email" name="email" autocomplete="email" required></label>
            <label>Phone (optional)<input type="tel" name="phone" autocomplete="tel"></label>
            <p class="t-form-msg" role="status"></p>
            <div><button class="t-btn" type="submit">Send it to PJ</button></div>
        </form>
        <div class="t-done" hidden><b>Sent.</b><p>PJ reads these himself. You'll get an email back.</p></div>
    </div>
    <div class="t-ticket">
        <h3>The menu</h3>
        <ol><li>1 reel + 10 photos <span>$1,000</span></li><li>2 videos, 2 stories, 10 photos <span>$2,000+</span></li></ol>
        <p>Food's on you, the hype's on us.</p>
        <div style="margin-top:14px"><a href="/services" style="color:var(--navy);font-weight:700">Full package details</a></div>
    </div>
</div></section>
''' % ('{:,}+'.format(whole // 10000 * 10000), e(data['yearViews']), ''.join('<div><dt>followers on %s</dt><dd>%s</dd></div>' % (e(n), e(x)) for n, x in data['followers']), stories_html(stories),
       ''.join('<span><i class="%s"></i>%s</span>' % p for p in PLATFORMS), rows, e(data['checked']), alltime_html(stories), FORM)
    return page('results', 'Restaurant Marketing Results | Traveling Tastebuds',
                'Real view counts from PJ of Traveling Tastebuds, one of South Jersey\'s food reviewers. See what a single video did for local restaurants and book a shoot.',
                [('Home', '/'), ('Results', '/results')], body)

def trip_pages(trips, by_name, unsure, streets, ranked):
    """One page per day trip, plus the list of them."""
    urls, cards = [], ''
    for t in trips:
        for n in [x['spot'] for x in t['stops']] + t['swaps']:
            if n not in by_name or n in unsure:
                raise SystemExit('data/day-trips.json: "%s" is %s' % (n, 'in data/unconfirmed.json' if n in by_name else 'not in data/spots.json'))
        stops = [(x, by_name[x['spot']]) for x in t['stops']]
        route = directions(*[(s, streets.get(s['name'])) for _, s in stops])
        rows, last = '', None
        for i, (x, s) in enumerate(stops):
            if last:
                d = miles((last['lat'], last['lng']), (s['lat'], s['lng']))
                rows += '<li class="t-hop"><i class="fas fa-%s" aria-hidden="true"></i> %s</li>\n' % (
                    ('person-walking', 'Right around the corner') if d < .15 else ('person-walking' if d < 1 else 'car', '%.1f miles, as the gull flies' % d))
            last = s
            top = sorted(ranked[s['name']], key=lambda r: r[0])[:2]
            where = ', '.join(p for p in (streets.get(s['name']), s['location'].split(',')[0]) if p)
            rows += '''<li class="t-stop"><div class="t-stop-time"><b>%s</b><span>%s</span></div><div class="t-stop-card">
    <h2><a href="/spots/%s">%s</a></h2><p>%s</p><p class="t-stop-where">%s</p>%s
    <div class="t-links">%s<a href="%s" target="_blank" rel="noopener"><i class="fas fa-diamond-turn-right"></i> Directions</a></div>
</div></li>
''' % (e(x['time']), e(x['what']), slug(s['name']), e(s['name']), e(x['line']), e(where),
       '<div class="badge-row">%s</div>' % ''.join('<a class="t-badge" href="/top-5/%s">#%d %s</a>' % (L['slug'], r, e(re.sub(r'^Top \d+ ', '', L['title']))) for r, L in top) if top else '',
       re.sub(r'<a href="/food-map.*?</a>', '', links(s))[len('<div class="t-links">'):-len('</div>')], e(directions((s, streets.get(s['name'])))))
        lat, lng = [sum(s[k] for _, s in stops) / len(stops) for k in ('lat', 'lng')]
        x, y = project(lat, lng)
        art = ('<div class="t-town-map"><svg viewBox="%.0f %.0f 260 260" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Map showing where %s is"><image href="/Images/region-map.svg" width="%d" height="%d"/>'
               '<circle class="m-ring" cx="%.0f" cy="%.0f" r="17"/><circle class="m-dot" cx="%.0f" cy="%.0f" r="8"/><g class="m-label"><text x="%.0f" y="%.0f" text-anchor="middle">%s</text></g></svg></div>') % (
            x - 130, y - 130, e(t['town']), REGION['width'], REGION['height'], x, y, x, y, x, y + 42, e(t['town']))
        if t.get('image'):
            art = '<img class="t-trip-pic" src="/Images/site/%s.jpg" alt="%s">' % (e(t['image']), e(t['alt']))
        others = ''.join('<a href="/day-trips/%s">%s</a>' % (o['slug'], e(o['town'])) for o in trips if o is not t)
        body = '''<section class="t-town-hero"><div>
        <p class="t-crumb"><a href="/day-trips/">All day trips</a></p>
        <h1>%s</h1>
        <p class="t-sub">%s</p>
        <div class="t-btns"><a class="t-btn" href="%s" target="_blank" rel="noopener"><i class="fas fa-route"></i> Open the whole route</a><button class="t-btn t-btn-2" type="button" data-share-page><i class="fas fa-share"></i> <span>Send it to a friend</span></button></div>
    </div>%s</section>
<main class="t-band"><div class="t-wrap" style="max-width:860px"><ol class="t-trip">
%s</ol>
<p class="t-warn" style="margin-top:34px"><b>Call before you drive.</b> %s</p>
<h2 class="t-h2 t-near">Not feeling one of those?</h2><div class="t-cards">
%s</div></div></main>
<section class="t-band t-navy"><div class="t-wrap"><h2 class="t-h2">Got another free day?</h2><div class="t-chips">%s</div></div></section>
''' % (e(t['hero']), e(t['intro']), e(route), art, rows,
       'Hours change, and some counters close when they sell out.' if t['slug'] == 'south-philly' else 'Hours change, and a lot of Shore spots close or cut back in the off-season.',
       ''.join(card(by_name[n], town=True) for n in t['swaps']), others)
        urls.append(page('day-trips/' + t['slug'], '%s: Where to Eat in 5 Stops | Traveling Tastebuds' % t['hero'],
                         'A full day of eating in %s from PJ of Traveling Tastebuds: %s. Times, videos and directions.' % (t['town'], join([s['name'] for _, s in stops])),
                         [('Home', '/'), ('Day Trips', '/day-trips/'), (t['town'], '/day-trips/' + t['slug'])], body, [s for _, s in stops]))
        cards += '<a class="t-tripcard" href="/day-trips/%s"><b>%s</b><span>%s</span><em>5 stops, %s to %s</em></a>\n' % (
            t['slug'], e(t['town']), e(' / '.join(s['name'] for _, s in stops)), e(t['stops'][0]['time'].lower().replace(' ', '')), e(t['stops'][-1]['time'].lower().replace(' ', '')))
    body = '''<section class="t-band t-navy"><div class="t-wrap"><p class="t-note">I planned it, you drive</p><h1 class="t-h2" style="font-size:clamp(56px,7.8vw,112px)">Eat your way through a day</h1><p class="t-sub">Pick a town. Each trip has five stops in order, breakfast to last call, with my videos and one button for the whole route.</p></div></section>
<main class="t-band"><div class="t-wrap"><div class="t-trips">
%s</div><p class="t-sub" style="margin-top:34px!important">Want a different town? <a href="/where-should-i-eat">Let me pick one spot for you</a>, or <a href="/best-food/">browse every town</a>.</p></div></main>
''' % cards
    urls.insert(0, page('day-trips/', 'Food Day Trips: Wildwood, Cape May, Philly and More | Traveling Tastebuds',
                        'One-day eating plans from PJ of Traveling Tastebuds. Five stops each in %s.' % join([t['town'] for t in trips]),
                        [('Home', '/'), ('Day Trips', '/day-trips/')], body))
    return urls, cards

def reel_cards(reels, by_name):
    """The homepage video carousel."""
    out = ''
    for r in reels:
        s = by_name.get(r['spot'])
        if not s or not s.get('tiktokId'):
            raise SystemExit('data/reels.json: "%s" is not in data/spots.json or has no tiktokId' % r['spot'])
        for ext in ('mp4', 'jpg'):
            if not os.path.exists(os.path.join(ROOT, 'Images/clips', r['clip'] + '.' + ext)):
                raise SystemExit('data/reels.json: Images/clips/%s.%s is missing' % (r['clip'], ext))
        out += ('<a class="t-clip" data-tiktok="{0}" href="https://www.tiktok.com/@travelingtastebuds/video/{0}" target="_blank" rel="noopener">'
                '<img src="/Images/clips/{1}.jpg" alt="" loading="lazy" width="432" height="768"><video data-src="/Images/clips/{1}.mp4" muted playsinline preload="none" aria-hidden="true" tabindex="-1"></video>'
                '<span class="t-clip-play" aria-hidden="true"><i class="fas fa-play"></i></span><span class="t-clip-name"><b>{2}</b>{3}<span class="t-sr"> (watch the review)</span></span></a>\n').format(
            e(s['tiktokId']), e(r['clip']), e(s['name']), e(s['location']))
    return out

def events_page(events):
    out = ''
    for ev in events:
        art = '<img src="/Images/site/%s.jpg" alt="%s" loading="lazy">' % (e(ev['image']), e(ev['alt'])) if ev.get('image') else '<div class="t-event-art" aria-hidden="true">%s</div>' % e(ev['when'])
        out += '''<article class="t-event %s" data-until="%s">%s<div>
    <p class="t-event-when">%s</p><h2>%s</h2><p class="t-event-where"><i class="fas fa-location-dot" aria-hidden="true"></i> %s</p>
    <p>%s</p><p class="t-event-status">%s</p>
    <div class="t-btns"><a class="t-btn" href="#first" data-pick="%s">Tell me first</a>%s</div>
</div></article>
''' % (e(ev.get('color')), e(ev['ends']), art, e(ev['when']), e(ev['name']), e(ev['where']), e(ev['text']), e(ev['status']), e(ev['name']),
       '<a class="t-btn t-btn-2" href="%s">See last year</a>' % e(ev['link']) if ev.get('link') else '')
    body = '''<section class="t-band t-red"><div class="t-wrap"><p class="t-note">come hang out</p><h1 class="t-h2" style="font-size:clamp(60px,8.4vw,124px)">Eat with me in real life</h1><p class="t-sub">Parties, cornhole and an excuse to get everybody in the same place.</p></div></section>
<main class="t-band"><div class="t-wrap t-events">
%s<p class="t-events-none t-sub"%s>Nothing on the calendar right now. Leave your email below and you'll know before anybody else.</p>
</div></main>
<section class="t-band t-navy" id="first"><div class="t-wrap t-sign-up">
    <div>
        <h2 class="t-h2">Hear about it first</h2>
        <p class="t-sub">Dates, tickets and team sign-ups go to this list before they go on Instagram.</p>
        <form class="t-form" style="margin-top:26px" data-ttb-form action="%s" method="POST">
            <input type="hidden" name="_subject" value="Website: events list">
            <input class="hp" type="text" name="_gotcha" tabindex="-1" autocomplete="off" aria-hidden="true">
            <label>Which one?<select name="event" id="which"><option>All of them</option>%s</select></label>
            <label>I want to<select name="interest"><option>Come out</option><option>Play or compete</option><option>Sponsor or be a vendor</option></select></label>
            <label>Email<input type="email" name="email" autocomplete="email" required></label>
            <p class="t-form-msg" role="status"></p>
            <div><button class="t-btn" type="submit">Put me on the list</button></div>
        </form>
        <div class="t-done" hidden><b>You're on the list.</b><p>You'll hear from us when there's a date.</p></div>
    </div>
    <figure class="t-pol"><img src="/Images/site/cornhole-champs.jpg" style="aspect-ratio:1300/793" alt="PJ and the 2026 Cornhole Classic champions holding their trophies" loading="lazy"><figcaption>your 2026 champs<small>Photo: @itsmediabymo</small></figcaption></figure>
</div></section>
<section class="t-band t-deep" style="padding-block:34px"><div class="t-wrap"><p>Cornhole photos by <a href="https://www.instagram.com/itsmediabymo/">@itsmediabymo</a>.</p></div></section>
<script>
(function () {
    var today = new Date(), left = 0, box = document.querySelector('.t-events'), select = document.getElementById('which');
    today = [today.getFullYear(), ('0' + (today.getMonth() + 1)).slice(-2), ('0' + today.getDate()).slice(-2)].join('-');
    box.querySelectorAll('[data-until]').forEach(function (el) {
        var pick = el.querySelector('[data-pick]');
        if (el.dataset.until >= today) { left++; } else {
            el.hidden = true;
            [].slice.call(select.options).forEach(function (o) { if (o.text === pick.dataset.pick) o.remove(); });
        }
        pick.addEventListener('click', function () { select.value = pick.dataset.pick; });
    });
    box.querySelector('.t-events-none').hidden = left > 0;
})();
</script>
''' % (out, ' hidden' if events else '', FORM, ''.join('<option>%s</option>' % e(ev['name']) for ev in events))
    return page('events', 'Events: Parties, Cornhole and More | Traveling Tastebuds',
                'Come eat, drink and play cornhole with Traveling Tastebuds. See what\'s coming up in South Jersey and at the Shore, and hear about it first.',
                [('Home', '/'), ('Events', '/events')], body)

def main():
    spots, lists = load('data/spots.json'), load('data/top5.json')
    by_name = {s['name']: s for s in spots}
    unsure = set(load('data/unconfirmed.json'))
    for n in unsure - set(by_name):
        raise SystemExit('data/unconfirmed.json: "%s" is not in data/spots.json' % n)
    streets = load('data/addresses.json')
    trips = load('data/day-trips.json')
    twice = [k for k, v in collections.Counter(slug(s['name']) for s in spots).items() if v > 1]
    if twice:
        raise SystemExit('data/spots.json: these names would share a page: ' + ', '.join(twice))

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
        trip = next((t for t in trips if any(by_name[x['spot']]['location'] == k for x in t['stops'])), None)
        trip = '<a class="t-btn t-btn-2" href="/day-trips/%s"><i class="fas fa-route"></i> Make a day of it</a>' % trip['slug'] if trip else ''
        body = '''<section class="t-town-hero%s"><div>
        <p class="t-crumb"><a href="/best-food/">All towns</a></p>
        <h1>Best food in %s, %s</h1>
        <p class="t-sub">%s</p>
        <div class="t-btns"><a class="t-btn" href="/food-map?q=%s"><i class="fas fa-map-location-dot"></i> See them on the map</a>%s</div>
    </div>%s</section>
    <main class="t-band"><div class="t-wrap">
''' % ('' if svg else ' solo', e(town), st, e(intro), e(town.lower().replace(' ', '+')), trip, svg)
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
    body += '<main class="t-band"><div class="t-wrap"><ul class="t-check">\n%s</ul><p class="t-sub" style="margin-top:28px!important">Hours change, so check before you drive. When you hit one, tag <a href="https://www.instagram.com/the.traveling.tastebuds/">@the.traveling.tastebuds</a>. Your checks count toward <a href="/been-there">your full score</a> too.</p></div></main>\n' % rows
    body += '''<script>
(function () {
    var boxes = document.querySelectorAll('[data-spot]'), out = document.getElementById('eaten'), saved = {};
    try { saved = JSON.parse(localStorage.getItem('ttbBeen')) || {}; } catch (e) { /* private mode */ }
    function show() { out.textContent = document.querySelectorAll('[data-spot]:checked').length + ' of ' + boxes.length + ' eaten.'; }
    boxes.forEach(function (b) {
        b.checked = !!saved[b.dataset.spot];
        b.addEventListener('change', function () {
            if (b.checked) saved[b.dataset.spot] = 1; else delete saved[b.dataset.spot];
            try { localStorage.setItem('ttbBeen', JSON.stringify(saved)); } catch (e) { /* private mode */ }
            show();
        });
    });
    show();
})();
</script>
'''
    page('the-25', 'The 25 Spots You Have to Try | Traveling Tastebuds', "PJ's 25 must-try spots in South Jersey, Philly and the Shore.", [('Home', '/')], body, index=False)

    # ----- restaurant pages -----
    old = os.path.join(ROOT, 'spots')
    for f in os.listdir(old) if os.path.isdir(old) else ():
        if f.endswith('.html'):
            os.remove(os.path.join(old, f))
    open(os.path.join(ROOT, 'Images/region-map.svg'), 'w').write(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d"><path fill="#2a51a8" d="%s"/><path fill="none" stroke="#3b64bd" stroke-width="1.4" d="%s"/><path fill="none" stroke="#7ba3e6" stroke-width="2" stroke-dasharray="7 6" d="%s"/><g fill="#7ba3e6" opacity=".55">%s</g></svg>\n' % (
            REGION['width'], REGION['height'], REGION['land'], REGION['counties'], REGION['states'],
            ''.join('<circle cx="%.0f" cy="%.0f" r="4"/>' % project(s['lat'], s['lng']) for s in region)))
    urls += [u for u in (spot_page(s, spots, towns, ranked, unsure, streets.get(s['name'])) for s in spots) if u]

    # ----- picker, checklist and vote -----
    small = []
    for s in sorted(spots, key=lambda s: s['name'].lower()):
        tags = {str(t).lower() for t in s.get('tags') or []}
        row = {'s': slug(s['name']), 'n': s['name'], 't': s['location'], 'a': s['lat'], 'o': s['lng'], 'f': [f[2] for f in FOODS if tags & set(f[3])]}
        row.update({k: v for k, v in (('d', s.get('snippet')), ('k', s.get('tiktokId')), ('i', s.get('instagramCode')), ('y', s.get('youtubeId')), ('g', logo(s)), ('x', s['name'] in unsure and 1)) if v})
        small.append(row)
    json.dump(small, open(os.path.join(ROOT, 'data/picks.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    tail = '<script src="/js/ttb-config.js"></script>\n<script src="/js/eat.js"></script>\n'
    urls.append(page('where-should-i-eat', 'Where Should I Eat? Let PJ Pick | Traveling Tastebuds',
                     "Can't decide where to eat in South Jersey, Philly or the Shore? Pick a craving and how far you'll drive, and get one of PJ's spots with his video.",
                     [('Home', '/'), ('Where Should I Eat?', '/where-should-i-eat')], '<main>' + picker(towns, middle, 'h1') + '</main>\n' + VOTE + tail))
    urls.append(page('vote', 'Vote on Where PJ Goes Next | Traveling Tastebuds', 'Pick where PJ of Traveling Tastebuds eats next. New vote every week.',
                     [('Home', '/'), ('Vote', '/vote')], '<main>' + VOTE.replace('h2', 'h1', 1).replace('</h2>', '</h1>').replace('t-h1', 't-h2') + '</main>\n' + picker(towns, middle) + tail))
    urls.append(page('been-there', "How Many of PJ's Spots Have You Been To? | Traveling Tastebuds", "Check off the places you've eaten from PJ's food map, get your score and share it.",
                     [('Home', '/'), ('How many have you been to?', '/been-there')], '''<section class="t-band t-red"><div class="t-wrap t-score" data-score>
    <div><p class="t-note">be honest</p><h1 class="t-h2">How many have you been to?</h1><p class="t-sub">I've eaten at %d. Check off yours. It saves on this phone or computer, no account needed.</p></div>
    <div class="t-score-box"><b><span data-n>0</span><small>of %d</small></b><p data-rank></p><button class="t-btn" type="button" data-share>Share my score</button><p class="t-form-msg" role="status"></p></div>
</div></section>
<main class="t-band"><div class="t-wrap" data-been-list>
    <div class="t-find"><input type="search" placeholder="Find a town or a place" aria-label="Find a town or a place"><div class="t-opts">%s</div></div>
    <div data-rows><p>Loading the list...</p></div>
</div></main>
''' % (len(spots), len(spots), chips('show', [('all', 'All'), ('been', 'Been there'), ('not', 'Still need to try')])) + tail))

    # ----- results, day trips and events -----
    urls.append(results_page(load('data/results.json'), by_name,
                             load(os.environ.get('TTB_STORIES') or 'data/stories.json')))
    trip_urls, trip_cards = trip_pages(trips, by_name, unsure, streets, ranked)
    urls += trip_urls
    urls.append(events_page(load('data/events.json')))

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
    blocks = {
        'spot-count': str(len(spots)),
        'map': map_svg(dots, '40 90 960 880', 'Map of South Jersey, Philadelphia and the Shore with a dot for every spot PJ has reviewed', '<text class="m-sea" x="800" y="655">the ocean</text>' + labels),
        'cravings': tiles,
        'picker': picker(towns, middle),
        'vote': VOTE,
        'trips': trip_cards,
        'signs': signs(order, towns, 12),
        'town-total': str(len(order)),
        'ranks': rank_rows,
        'reels': reel_cards(load('data/reels.json'), by_name),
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
    x = re.sub(r'\s*<url>\s*<loc>%s/(?:(?:best-food|top-5|spots|day-trips)/[^<]*|where-should-i-eat|vote|been-there|results|events)</loc>.*?</url>' % re.escape(SITE), '', x, flags=re.S)
    today = datetime.date.today().isoformat()
    add = ''.join('\n    <url>\n        <loc>%s</loc>\n        <lastmod>%s</lastmod>\n        <changefreq>weekly</changefreq>\n        <priority>0.7</priority>\n    </url>' % (u, today) for u in urls)
    open(sm, 'w', encoding='utf-8').write(x.replace('\n</urlset>', add + '\n</urlset>'))
    print('built', len(spots), 'restaurant pages,', len(order), 'town pages,', len(lists), 'top 5 pages, the 25:', ', '.join(p['name'] for p, _, _ in picks))

if __name__ == '__main__':
    main()
