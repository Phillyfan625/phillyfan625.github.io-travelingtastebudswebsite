// "Where should I eat?" picker, the been-there checklist and score, and the weekly vote.
// Each part only runs on pages that have its markup (written by scripts/build_pages.py).
(function () {
    var spotsPromise = null;
    function getSpots() {
        spotsPromise = spotsPromise || fetch('/data/picks.json').then(function (r) {
            if (!r.ok) throw new Error('spots ' + r.status);
            return r.json();
        }).catch(function (err) { spotsPromise = null; throw err; });
        return spotsPromise;
    }
    function esc(s) {
        return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; });
    }
    function store(key, value) {
        try {
            if (value === undefined) return JSON.parse(localStorage.getItem(key));
            localStorage.setItem(key, JSON.stringify(value));
        } catch (e) { /* private mode */ }
        return null;
    }

    // ----- places the visitor has been: {slug: 1} -----
    var been = store('ttbBeen') || {};
    function setBeen(slug, on) {
        if (on) been[slug] = 1; else delete been[slug];
        store('ttbBeen', been);
    }

    document.querySelectorAll('[data-been]').forEach(function (b) {
        function show() {
            var on = !!been[b.dataset.been];
            b.setAttribute('aria-pressed', String(on));
            b.querySelector('span').textContent = on ? 'Been here' : 'I\'ve been here';
        }
        b.addEventListener('click', function () { setBeen(b.dataset.been, !been[b.dataset.been]); show(); });
        show();
    });

    // ----- picker -----
    function miles(a, b) {
        var k = Math.cos(39.8 * Math.PI / 180);
        return 69 * Math.sqrt(Math.pow(a[0] - b.a, 2) + Math.pow((a[1] - b.o) * k, 2));
    }
    document.querySelectorAll('[data-picker]').forEach(function (box) {
        var form = box.querySelector('form'), btn = form.querySelector('[type=submit]'), far = form.querySelector('[data-far]');
        var name = box.querySelector('.t-reel-name'), info = box.querySelector('.t-reel-info'), reel = box.querySelector('.t-reel');
        var shown = {}, here = null;

        form.elements.from.addEventListener('change', function () { far.hidden = !this.value; });
        form.addEventListener('change', function () { shown = {}; });

        function say(title, text) {
            reel.classList.remove('spin');
            name.textContent = title;
            info.innerHTML = '<p>' + esc(text) + '</p>';
            btn.disabled = false;
        }
        function start() {
            var from = form.elements.from.value;
            if (!from) return Promise.resolve(null);
            if (from !== 'me') return Promise.resolve(from.split(',').map(Number));
            if (here) return Promise.resolve(here);
            return new Promise(function (ok, no) {
                if (!navigator.geolocation) return no(new Error('location'));
                navigator.geolocation.getCurrentPosition(function (p) {
                    here = [p.coords.latitude, p.coords.longitude];
                    ok(here);
                }, function () { no(new Error('location')); }, { timeout: 10000, maximumAge: 600000 });
            });
        }
        function choices(all, at, max) {
            var food = form.elements.food.value;
            return all.filter(function (s) {
                if (s.x || !(s.k || s.i || s.y)) return false; // only confirmed places PJ has on video
                if (food && s.f.indexOf(food) < 0) return false;
                return at ? miles(at, s) <= max : /(NJ|PA)$/.test(s.t) && s.o > -76.2;
            });
        }
        function result(s, at, far) {
            var watch = s.k ? '<a class="t-btn" data-tiktok="' + esc(s.k) + '" href="https://www.tiktok.com/@travelingtastebuds/video/' + esc(s.k) + '" target="_blank" rel="noopener">Watch the review</a>'
                : '<a class="t-btn" href="' + (s.i ? 'https://www.instagram.com/reel/' + esc(s.i) + '/' : 'https://www.youtube.com/shorts/' + esc(s.y)) + '" target="_blank" rel="noopener">Watch the review</a>';
            var dist = at ? Math.round(miles(at, s)) : 0;
            reel.classList.remove('spin');
            name.textContent = s.n;
            info.innerHTML = (s.g ? '<img src="' + esc(s.g) + '" alt="">' : '') +
                '<p><b>' + esc(s.t) + (at ? ', ' + (dist < 2 ? 'right around the corner' : 'about ' + dist + ' miles away') : '') + '</b>' + esc(far ? 'Nothing closer has what you want, but this one does.' : s.d || '') + '</p>' +
                '<div class="t-btns">' + watch + '<a class="t-btn t-btn-2" href="' + '/spots/' + s.s + '">Address and directions</a></div>';
            btn.textContent = 'Nah, spin again';
            btn.disabled = false;
        }

        form.addEventListener('submit', function (ev) {
            ev.preventDefault();
            btn.disabled = true;
            info.innerHTML = '';
            name.textContent = form.elements.from.value === 'me' && !here ? 'Finding you...' : 'Thinking...';
            Promise.all([getSpots(), start()]).then(function (got) {
                var at = got[1], pool = choices(got[0], at, Number(form.elements.far.value)), far = false;
                if (!pool.length && at) { // nothing in range: offer the closest one instead
                    far = true;
                    pool = choices(got[0], at, 150).sort(function (a, b) { return miles(at, a) - miles(at, b); }).slice(0, 1);
                }
                if (!pool.length) return say('Nothing around there', 'Try a different craving or a different starting point.');
                var fresh = pool.filter(function (s) { return !shown[s.s]; });
                if (!fresh.length) { shown = {}; fresh = pool; }
                var win = fresh[Math.floor(Math.random() * fresh.length)];
                shown[win.s] = 1;
                if (matchMedia('(max-width: 900px)').matches) reel.scrollIntoView({ block: 'center', behavior: 'smooth' });
                if (matchMedia('(prefers-reduced-motion: reduce)').matches) return result(win, at, far);
                reel.classList.add('spin');
                reel.setAttribute('aria-live', 'off');
                var n = 0;
                (function tick() {
                    if (n++ > 15) { reel.setAttribute('aria-live', 'polite'); return result(win, at, far); }
                    name.textContent = pool[Math.floor(Math.random() * pool.length)].n;
                    setTimeout(tick, 45 + n * n);
                })();
            }).catch(function (err) {
                if (err.message === 'location') say('Can\'t find you', 'Your location is off for this site. Pick a town to start from instead.');
                else say('That didn\'t load', 'Check your connection and try again.');
            });
        });
    });

    // ----- checklist and score -----
    var RANKS = [[0, 'Haven\'t left the driveway'], [1, 'Just getting hungry'], [10, 'Knows a guy'], [25, 'Certified regular'], [50, 'Road trip ready'], [100, 'Honorary Tastebud'], [250, 'Are you following me?']];
    function rankOf(n) { return RANKS.filter(function (r) { return n >= r[0]; }).pop()[1]; }

    var list = document.querySelector('[data-been-list]'), score = document.querySelector('[data-score]');
    if (list && score) getSpots().then(function (all) {
        var rows = list.querySelector('[data-rows]'), find = list.querySelector('input[type=search]'), msg = score.querySelector('.t-form-msg');
        var towns = {};
        all.forEach(function (s) { (towns[s.t] = towns[s.t] || []).push(s); });
        var order = Object.keys(towns).sort(function (a, b) { return towns[b].length - towns[a].length || a.localeCompare(b); });
        rows.innerHTML = order.map(function (t) {
            return '<section class="t-town-list"><h2>' + esc(t) + ' <small></small></h2><ul class="t-check">' + towns[t].map(function (s) {
                return '<li data-q="' + esc((s.n + ' ' + s.t).toLowerCase()) + '"><label><input type="checkbox" value="' + s.s + '"' + (been[s.s] ? ' checked' : '') + '><b>' + esc(s.n) + '</b><span>' + esc(s.d || '') + '</span></label><a href="' + '/spots/' + s.s + '" aria-label="About ' + esc(s.n) + '">Info</a></li>';
            }).join('') + '</ul></section>';
        }).join('') + '<p class="t-none" hidden>Nothing matches. Know a place I missed? <a href="/get-on-the-map?for=fan">Tell me about it</a>.</p>';
        var known = {};
        all.forEach(function (s) { known[s.s] = 1; });
        function total() { return Object.keys(been).filter(function (k) { return known[k]; }).length; }
        function tally() {
            var n = total();
            score.querySelector('[data-n]').textContent = n;
            score.querySelector('[data-rank]').textContent = rankOf(n);
            rows.querySelectorAll('.t-town-list').forEach(function (sec) {
                sec.querySelector('small').textContent = sec.querySelectorAll('input:checked').length + ' of ' + sec.querySelectorAll('input').length;
            });
        }
        function filter() {
            var q = find.value.trim().toLowerCase(), show = list.querySelector('[name=show]:checked').value, any = false;
            rows.querySelectorAll('.t-town-list').forEach(function (sec) {
                var some = false;
                sec.querySelectorAll('li').forEach(function (li) {
                    var on = li.querySelector('input').checked;
                    li.hidden = (q && li.dataset.q.indexOf(q) < 0) || (show === 'been' && !on) || (show === 'not' && on);
                    some = some || !li.hidden;
                });
                sec.hidden = !some;
                any = any || some;
            });
            rows.querySelector('.t-none').hidden = any;
        }
        rows.addEventListener('change', function (e) { setBeen(e.target.value, e.target.checked); tally(); });
        find.addEventListener('input', filter);
        list.querySelectorAll('[name=show]').forEach(function (r) { r.addEventListener('change', filter); });
        tally();

        // Draws a picture of the score, sized for an Instagram post.
        function picture(n) {
            var logo = new Image();
            var ready = new Promise(function (ok) { logo.onload = logo.onerror = ok; });
            logo.src = '/Images/ttbLogo.png';
            return Promise.all([ready, document.fonts.load('400 100px "Bebas Neue"'), document.fonts.load('400 60px "Permanent Marker"')]).then(function () {
                var c = document.createElement('canvas'), g = c.getContext('2d');
                c.width = 1080; c.height = 1350;
                g.fillStyle = '#1f408c'; g.fillRect(0, 0, 1080, 1350);
                g.fillStyle = '#d4402b'; g.fillRect(0, 1190, 1080, 160);
                if (logo.naturalWidth) {
                    g.fillStyle = '#fff'; g.beginPath(); g.arc(540, 170, 115, 0, 7); g.fill();
                    var k = 170 / Math.max(logo.naturalWidth, logo.naturalHeight);
                    g.drawImage(logo, 540 - logo.naturalWidth * k / 2, 170 - logo.naturalHeight * k / 2, logo.naturalWidth * k, logo.naturalHeight * k);
                }
                g.textAlign = 'center';
                function line(text, y, font, color) { g.font = font; g.fillStyle = color; g.fillText(text, 540, y, 980); }
                line('I\'ve been to', 410, '400 100px "Bebas Neue"', '#fff');
                line(String(n), 790, '400 460px "Bebas Neue"', '#f2b33d');
                line('of PJ\'s ' + all.length + ' food spots', 910, '400 100px "Bebas Neue"', '#fff');
                line(rankOf(n), 1055, '400 64px "Permanent Marker"', '#8cc4ec');
                line('What\'s your score? travelingtastebuds.org/been-there', 1290, '400 56px "Bebas Neue"', '#fff');
                return new Promise(function (ok, no) { c.toBlob(function (b) { if (b) ok(b); else no(new Error('image')); }, 'image/png'); });
            });
        }
        score.querySelector('[data-share]').addEventListener('click', function () {
            var n = total();
            msg.textContent = 'Making your picture...';
            picture(n).then(function (blob) {
                var file = new File([blob], 'my-ttb-score.png', { type: 'image/png' });
                var data = { files: [file], text: 'I\'ve been to ' + n + ' of PJ\'s ' + all.length + ' food spots. What\'s your score? https://travelingtastebuds.org/been-there' };
                if (navigator.canShare && navigator.canShare(data)) {
                    msg.textContent = '';
                    return navigator.share(data).catch(function (e) { if (e.name !== 'AbortError') save(blob); });
                }
                save(blob);
            }).catch(function () { msg.textContent = 'The picture didn\'t work. A screenshot of this page does the trick too.'; });
        });
        function save(blob) {
            var a = document.createElement('a');
            a.href = URL.createObjectURL(blob);
            a.download = 'my-ttb-score.png';
            a.click();
            setTimeout(function () { URL.revokeObjectURL(a.href); }, 10000);
            msg.textContent = 'Saved. Post it and tag @the.traveling.tastebuds.';
        }
    }).catch(function () {
        list.querySelector('[data-rows]').innerHTML = '<p>The list didn\'t load. Refresh to try again.</p>';
    });

    // ----- weekly vote -----
    // Counting happens on the TTB API. It can take up to a minute to wake up, so it gets a
    // nudge as soon as the vote scrolls into view, and a vote only shows as counted once it is.
    var poll = document.querySelector('[data-poll]');
    if (poll) {
        var ask = poll.querySelector('.t-poll-q'), opts = poll.querySelector('.t-poll-opts'), note = poll.querySelector('.t-poll-msg');
        var api = function (id, body) {
            var ctl = new AbortController(), timer = setTimeout(function () { ctl.abort(); }, 75000);
            return fetch(String(window.TTB_API_URL || '').replace(/\/+$/, '') + '/api/polls/' + id, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: ctl.signal } : { signal: ctl.signal })
                .then(function (r) { if (!r.ok) throw new Error('vote ' + r.status); return r.json(); })
                .then(function (j) { return j.counts; })
                .finally(function () { clearTimeout(timer); });
        };
        fetch('/data/polls.json').then(function (r) { return r.json(); }).then(function (polls) {
            var d = new Date(), today = [d.getFullYear(), ('0' + (d.getMonth() + 1)).slice(-2), ('0' + d.getDate()).slice(-2)].join('-');
            var open = polls.filter(function (p) { return p.starts <= today; }).sort(function (a, b) { return a.starts < b.starts ? 1 : -1; });
            if (!open.length) { poll.closest('section').hidden = true; return; }
            var now = open[0], votes = store('ttbVotes') || {}, mine = votes[now.id];
            ask.textContent = now.question;
            opts.innerHTML = now.options.map(function (o) {
                return '<button type="button" value="' + esc(o.id) + '"><i></i><span>' + esc(o.label) + '</span><b></b></button>';
            }).join('');
            var buttons = opts.querySelectorAll('button');
            function mark() { buttons.forEach(function (b) { b.setAttribute('aria-pressed', String(b.value === mine)); }); }
            function results(counts) {
                var sum = now.options.reduce(function (n, o) { return n + (counts[o.id] || 0); }, 0);
                buttons.forEach(function (b) {
                    var pct = sum ? Math.round(100 * (counts[b.value] || 0) / sum) : 0;
                    b.querySelector('i').style.width = pct + '%';
                    b.querySelector('b').textContent = pct + '%';
                });
                note.textContent = sum + (sum === 1 ? ' vote' : ' votes') + ' so far. Tap another one to change yours.';
            }
            mark();
            opts.addEventListener('click', function (e) {
                var b = e.target.closest('button');
                if (!b) return;
                var before = mine, voter = store('ttbVoter');
                if (!voter) {
                    voter = Array.from(crypto.getRandomValues(new Uint8Array(16)), function (x) { return ('0' + x.toString(16)).slice(-2); }).join('');
                    store('ttbVoter', voter);
                }
                mine = b.value;
                mark();
                buttons.forEach(function (x) { x.disabled = true; });
                note.textContent = 'Counting your vote. The first one of the day can take a minute...';
                api(now.id, { option: mine, voter: voter }).then(function (counts) {
                    votes[now.id] = mine;
                    store('ttbVotes', votes);
                    results(counts);
                }).catch(function () {
                    mine = before;
                    mark();
                    note.textContent = 'That vote didn\'t go through. Give it another tap in a minute.';
                }).finally(function () { buttons.forEach(function (x) { x.disabled = false; }); });
            });
            function wake() {
                api(now.id).then(function (counts) { if (mine) results(counts); }).catch(function () { /* voting itself reports problems */ });
                var last = open[1];
                if (last) api(last.id).then(function (c) {
                    var top = last.options.slice().sort(function (a, b) { return c[b.id] - c[a.id]; });
                    if (c[top[0].id] > c[top[1].id]) {
                        var p = document.createElement('p');
                        p.className = 't-poll-last';
                        p.textContent = 'Last vote\'s winner: ' + top[0].label;
                        opts.after(p);
                    }
                }).catch(function () { /* nothing to show */ });
            }
            if (window.IntersectionObserver) {
                var io = new IntersectionObserver(function (es) {
                    if (es.some(function (x) { return x.isIntersecting; })) { io.disconnect(); wake(); }
                }, { rootMargin: '600px' });
                io.observe(poll);
            } else wake();
        }).catch(function () { poll.closest('section').hidden = true; });
    }
})();
