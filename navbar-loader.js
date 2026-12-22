// Site navigation, shared by every page. Include it as the first thing in <body>:
//   <script src="/navbar-loader.js"></script>
(function () {
    var links = [
        ['/food-map', 'Food Map'],
        ['/where-should-i-eat', 'Pick for Me'],
        ['/best-food/', 'Towns & Top 5s'],
        ['/day-trips/', 'Day Trips'],
        ['/food-reviews', 'Reviews'],
        ['/events', 'Events'],
        ['/merch', 'Merch'],
        ['/about', 'About']
    ];
    var here = location.pathname.replace(/\.html$/, '');
    function item(l) {
        var on = l[0] === here || (l[0] === '/best-food/' && /^\/(best-food|top-5)\//.test(here)) || (l[0] === '/day-trips/' && here.indexOf('/day-trips/') === 0);
        return '<a href="' + l[0] + '"' + (on ? ' aria-current="page"' : '') + '>' + l[1] + '</a>';
    }
    document.currentScript.insertAdjacentHTML('afterend',
        '<nav class="t-nav" aria-label="Main">' +
        '<a class="t-nav-brand" href="/"><img src="/Images/ttbLogo.png" alt="" width="48" height="48">Traveling Tastebuds</a>' +
        '<button class="t-nav-toggle" type="button" aria-label="Menu" aria-expanded="false" aria-controls="tNavLinks"><i class="fas fa-bars"></i></button>' +
        '<div class="t-nav-links" id="tNavLinks">' + links.map(item).join('') +
        '<a class="t-nav-cta" href="/get-on-the-map">Own a Restaurant?</a></div></nav>');

    var nav = document.querySelector('.t-nav'), btn = nav.querySelector('.t-nav-toggle');
    btn.addEventListener('click', function () {
        btn.setAttribute('aria-expanded', String(nav.classList.toggle('open')));
    });
})();
