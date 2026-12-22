// Shared by the redesigned pages: footer, email/request forms, and the TikTok player.
(function () {
    var foot = document.getElementById('footer-container');
    if (foot && !foot.children.length) {
        fetch('/footer.html').then(function (r) { return r.text(); })
            .then(function (html) { foot.innerHTML = html; }).catch(function () {});
    }

    // <form data-ttb-form action="https://formspree.io/..." method="POST">
    // On success the element right after the form (class t-done) replaces it.
    // If the quick send is refused (for example Formspree wants a captcha), the browser
    // submits the form the normal way instead, so a message is never lost.
    document.querySelectorAll('form[data-ttb-form]').forEach(function (form) {
        form.addEventListener('submit', function (ev) {
            ev.preventDefault();
            var btn = form.querySelector('[type=submit]'), msg = form.querySelector('.t-form-msg');
            btn.disabled = true;
            msg.textContent = 'Sending...';
            fetch(form.action, { method: 'POST', body: new FormData(form), headers: { Accept: 'application/json' } })
                .then(function (r) {
                    if (r.ok) {
                        var done = form.nextElementSibling;
                        form.hidden = true;
                        form.style.display = 'none';
                        done.hidden = false;
                        done.setAttribute('tabindex', '-1');
                        done.focus();
                    } else if (r.status === 429) {
                        throw new Error('busy');
                    } else {
                        form.submit();
                    }
                })
                .catch(function () {
                    btn.disabled = false;
                    msg.innerHTML = 'That didn\'t go through. Try again in a minute, or email <a href="mailto:business@travelingtastebuds.org" style="color:inherit">business@travelingtastebuds.org</a>.';
                });
        });
    });

    // <button data-share-page><span>Send it</span></button>: phone share sheet, or copies the link.
    document.querySelectorAll('[data-share-page]').forEach(function (btn) {
        btn.addEventListener('click', function () {
            var url = location.href.split('#')[0], label = btn.querySelector('span');
            if (navigator.share) {
                navigator.share({ title: document.title, url: url }).catch(function () {});
            } else if (navigator.clipboard) {
                navigator.clipboard.writeText(url).then(function () { label.textContent = 'Link copied'; }, function () { label.textContent = 'Copy the link up top'; });
            } else {
                label.textContent = 'Copy the link up top';
            }
        });
    });

    // <a data-tiktok="123" href="https://www.tiktok.com/..."> plays in a pop-up.
    // Listens on the whole page so links added later (js/eat.js) work too.
    if (!window.HTMLDialogElement) return;
    var dlg, frame;
    function player() {
        dlg = document.createElement('dialog');
        dlg.className = 't-player';
        dlg.setAttribute('aria-label', 'TikTok review');
        dlg.style.cssText = 'border:0;border-radius:18px;padding:0;width:min(400px,94vw);height:min(760px,92vh);background:#0f2358';
        dlg.innerHTML = '<button type="button" class="t-btn" style="position:absolute;right:10px;top:10px;z-index:2;min-height:44px;padding:8px 16px">Close</button><iframe title="TikTok review" allow="encrypted-media; fullscreen" style="border:0;width:100%;height:100%"></iframe>';
        document.body.appendChild(dlg);
        frame = dlg.querySelector('iframe');
        dlg.querySelector('button').addEventListener('click', function () { dlg.close(); });
        dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
        dlg.addEventListener('close', function () { frame.removeAttribute('src'); });
    }
    document.addEventListener('click', function (e) {
        var a = e.target.closest && e.target.closest('a[data-tiktok]');
        if (!a || e.metaKey || e.ctrlKey || e.shiftKey) return;
        e.preventDefault();
        if (!dlg) player();
        frame.src = 'https://www.tiktok.com/embed/' + a.dataset.tiktok.replace(/\D/g, '');
        dlg.showModal();
    });
})();

// Homepage hero: changes photo every 5 seconds, with a pause button.
(function () {
    var box = document.getElementById('heroSlides');
    if (!box) return;
    var slides = box.querySelectorAll('figure'), btn = box.querySelector('button'), at = 0, timer = null;

    function load(i) {
        var img = slides[i].querySelector('img');
        if (img.dataset.src) { img.src = img.dataset.src; img.removeAttribute('data-src'); }
        return img;
    }
    function next() {
        var to = (at + 1) % slides.length, img = load(to);
        if (!img.complete || !img.naturalWidth) return; // still downloading: try again next time
        slides[at].classList.remove('on');
        slides[to].classList.add('on');
        at = to;
        load((to + 1) % slides.length);
    }
    function play(on) {
        clearInterval(timer);
        timer = on ? setInterval(next, 5000) : null;
        btn.setAttribute('aria-label', on ? 'Pause photos' : 'Play photos');
        btn.firstElementChild.className = on ? 'fas fa-pause' : 'fas fa-play';
    }
    btn.addEventListener('click', function () {
        if (!timer) next();
        play(!timer);
    });
    function start() {
        load(1);
        play(!matchMedia('(prefers-reduced-motion: reduce)').matches);
    }
    if (document.readyState === 'complete') start(); else addEventListener('load', start);
})();

// Homepage video carousel: the middle clip plays silently, then the next one slides in.
// Tapping the middle clip opens the full TikTok (above); tapping a side one brings it to the middle.
(function () {
    var track = document.querySelector('.t-clips-track');
    if (!track) return;
    var cards = [].slice.call(track.children), pauseBtn = document.querySelector('.t-clips-nav [data-pause]');
    var still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    var at = -1, paused = still, seen = false, waiting = null;

    function middle() {
        var center = track.scrollLeft + track.clientWidth / 2, best = 0, gap = Infinity;
        cards.forEach(function (c, i) {
            var d = Math.abs(c.offsetLeft + c.offsetWidth / 2 - center);
            if (d < gap) { gap = d; best = i; }
        });
        return best;
    }
    function go(i) {
        var c = cards[(i + cards.length) % cards.length];
        track.scrollTo({ left: c.offsetLeft + c.offsetWidth / 2 - track.clientWidth / 2, behavior: still ? 'auto' : 'smooth' });
    }
    function run() {
        var on = seen && !paused && !document.hidden && !document.querySelector('dialog[open]');
        cards.forEach(function (c, i) {
            var v = c.querySelector('video');
            if (i !== at || !on) { v.pause(); return; }
            if (!v.src) v.src = v.dataset.src;
            var p = v.play();
            if (p) p.catch(function () {}); // autoplay blocked: the photo stays up
        });
    }
    function pick() {
        var i = middle();
        if (i === at) return;
        at = i;
        cards.forEach(function (c, n) { c.classList.toggle('on', n === i); });
        cards[i].querySelector('video').currentTime = 0;
        run();
    }
    cards.forEach(function (c, i) {
        var v = c.querySelector('video');
        v.muted = true;
        v.addEventListener('playing', function () { v.classList.add('ready'); });
        v.addEventListener('ended', function () { if (i === at && !paused) go(i + 1); });
        c.addEventListener('click', function (e) {
            if (i !== at && e.detail) { e.preventDefault(); e.stopPropagation(); go(i); return; }
            setTimeout(run, 0); // stop the clip behind the player
        });
    });
    track.addEventListener('scroll', function () {
        clearTimeout(waiting);
        waiting = setTimeout(pick, 90);
    }, { passive: true });
    document.querySelectorAll('.t-clips-nav [data-go]').forEach(function (b) {
        b.addEventListener('click', function () { go(at + Number(b.dataset.go)); });
    });
    function label() {
        pauseBtn.setAttribute('aria-label', paused ? 'Play videos' : 'Pause videos');
        pauseBtn.firstElementChild.className = paused ? 'fas fa-play' : 'fas fa-pause';
    }
    pauseBtn.addEventListener('click', function () { paused = !paused; label(); run(); });
    document.addEventListener('visibilitychange', run);
    document.addEventListener('close', run, true); // the player closed
    new IntersectionObserver(function (en) { seen = en[en.length - 1].isIntersecting; run(); }, { threshold: .35 }).observe(track);
    label();
    pick();
})();
