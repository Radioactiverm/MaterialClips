import test from 'node:test'
import assert from 'node:assert/strict'
import { dur, groups, passwordRules, period, tenth, views } from './src/lib.js'
import { ACCENT_ROLES, GROUPS, LABELS, contrast, css, hexOf, unreadable } from './src/look.js'
import { ACCENTS, BASE } from './src/theme.js'
const ok = (p, u) => passwordRules(p, u).every(r => r.ok)
test('password rules match the server', () => {
  assert.ok(ok('violet-Bus-42-meadow', 'owner'))
  for (const p of ['', 'short1!', 'aaaaaaaaaaaaaaaa', 'password123456', 'clip-owner-2026-x']) assert.ok(!ok(p, 'clip-owner'), p)
})
test('times read naturally', () => {
  assert.equal(dur(65.4), '1:05'); assert.equal(dur(3661), '1:01:01'); assert.equal(tenth(65.34), '1:05.3'); assert.equal(views(1), '1 view')
})
test('clips are grouped in order', () => {
  const now = Date.UTC(2026, 11, 25, 12), day = 86400, list = [1, 3, 20, 40].map(d => ({ t: now / 1000 - d * day }))
  const g = groups(list, c => period(c.t, now))
  assert.deepEqual(g.map(x => x.clips.length), [2, 1, 1]); assert.equal(g[0].name, 'Last 7 days')
})
test('every colour of the theme can be changed, and only those', () => {
  const theme = [...Object.keys(BASE.dark), ...Object.keys(ACCENTS.green.dark)].sort()
  assert.deepEqual(Object.keys(LABELS).sort(), theme)
  assert.equal(GROUPS.flatMap(g => Object.keys(g[1])).length, theme.length)
  assert.deepEqual(ACCENT_ROLES.toSorted(), Object.keys(ACCENTS.green.light).sort())
})
test('the built-in colours are readable', () => {
  for (const a of Object.values(ACCENTS)) for (const m of ['dark', 'light']) assert.deepEqual(unreadable({ ...BASE[m], ...a[m] }), [])
  assert.equal(Math.round(contrast('#ffffff', '#000000')), 21)
  assert.deepEqual(unreadable({ ...BASE.dark, ...ACCENTS.green.dark, bg: '#e6e0e9' })[0], ['on-surface', 'bg'])
})
test('colour codes and rules', () => {
  assert.equal(hexOf(' 3366FF'), '#3366ff'); assert.equal(hexOf('#36f'), '#3366ff'); assert.equal(hexOf('red'), null); assert.equal(hexOf('#1234'), null)
  assert.equal(css({ dark: { bg: '#112233' }, light: {} }), ':root:root[data-accent][data-theme=dark]{--bg:#112233}'); assert.equal(css({ dark: {}, light: {} }), '')
})
