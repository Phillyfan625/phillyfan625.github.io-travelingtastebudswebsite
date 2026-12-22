/*
 * One-off helper: draws the land, county and state outlines used by the site's maps.
 * Writes scripts/region-map.json, which build_pages.py reads. Only needed again if the
 * map should cover a different area.
 *
 *   npm i us-atlas topojson-client && node scripts/make_region_map.js
 */
const fs = require('fs'), path = require('path');
const topo = require('topojson-client');
const us = JSON.parse(fs.readFileSync(require.resolve('us-atlas/counties-10m.json')));

// Keep in step with project() in build_pages.py
const BOX = { west: -75.95, east: -73.75, south: 38.82, north: 40.42, scale: 620 };
const KX = Math.cos(39.6 * Math.PI / 180);
const project = ([lng, lat]) => [
    +((lng - BOX.west) * KX * BOX.scale).toFixed(1),
    +((BOX.north - lat) * BOX.scale).toFixed(1)
];
const W = Math.round((BOX.east - BOX.west) * KX * BOX.scale), H = Math.round((BOX.north - BOX.south) * BOX.scale);
const near = ps => ps.some(([x, y]) => x > -60 && x < W + 60 && y > -60 && y < H + 60);
const line = ps => 'M' + ps.map(p => p.join(' ')).join('L');

const inArea = o => ({ type: 'GeometryCollection', geometries: o.geometries.filter(g => ['34', '42', '10', '24', '36'].includes(g.id.slice(0, 2))) });
const land = topo.merge(us, inArea(us.objects.states).geometries).coordinates
    .flat().map(r => r.map(project)).filter(near).map(r => line(r) + 'Z').join('');
const mesh = (o, f) => topo.mesh(us, inArea(o), f).coordinates.map(r => r.map(project)).filter(near).map(line).join('');

fs.writeFileSync(path.join(__dirname, 'region-map.json'), JSON.stringify({
    box: BOX, width: W, height: H, land,
    counties: mesh(us.objects.counties, (a, b) => a !== b && a.id.slice(0, 2) === b.id.slice(0, 2)),
    states: mesh(us.objects.states, (a, b) => a !== b)
}));
console.log(W, H);
