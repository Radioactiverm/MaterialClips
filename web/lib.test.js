import test from 'node:test'
import assert from 'node:assert/strict'
import { dur, groups, passwordRules, period, tenth, views } from './src/lib.js'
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
