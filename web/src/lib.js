export async function api(path, opts = {}) {
  const { json, ...o } = opts
  if (json !== undefined) { o.body = JSON.stringify(json); o.headers = { 'Content-Type': 'application/json' }; o.method ??= 'POST' }
  let r
  try { r = await fetch('/api' + path, o) } catch { throw new Error('Could not reach the server') }
  const d = await r.json().catch(() => ({}))
  if (!r.ok) throw Object.assign(new Error(typeof d.detail === 'string' ? d.detail : `Request failed (${r.status})`), { status: r.status })
  return d
}
export const dur = s => { s = Math.round(s || 0); const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = String(s % 60).padStart(2, '0'); return h ? `${h}:${String(m).padStart(2, '0')}:${x}` : `${m}:${x}` }
export const date = t => new Date(t * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
export const when = t => new Date(t * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
export const size = b => b > 1e9 ? (b / 1e9).toFixed(1) + ' GB' : Math.round(b / 1e6) + ' MB'
export const mins = s => s < 60 ? Math.round(s) + ' s' : s < 3600 ? Math.round(s / 60) + ' min' : (s / 3600).toFixed(1) + ' h'
// A steady colour per tag, spread around the wheel
export const hue = t => { let h = 7; for (const c of t.toLowerCase()) h = (h * 31 + c.codePointAt(0)) >>> 0; return (h * 137.508) % 360 | 0 }
export const clips = n => `${n} ${n === 1 ? 'clip' : 'clips'}`
export const hrefOf = c => `/?${c.kind}=${encodeURIComponent(c.key)}`
export const hueOf = c => c.hue ?? hue(c.name)
export async function copyText(t) { try { await navigator.clipboard.writeText(t); return true } catch { return false } }
// 1:05.3, for editing
export const tenth = s => { s = Math.max(0, Math.round(s * 10) / 10); return `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}` }
export const views = n => `${n} ${n === 1 ? 'view' : 'views'}`
// Clips in time order are read in these groups: the last week, then by month
export function period(t, now = Date.now()) {
  const d = new Date(t * 1000), age = (now - d) / 86400000
  if (age < 7) return 'Last 7 days'
  return d.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })
}
export function groups(list, by) {
  const out = []
  for (const c of list) { const name = by(c); if (out.at(-1)?.name !== name) out.push({ name, clips: [] }); out.at(-1).clips.push(c) }
  return out
}
// The same rules as valid_password() on the server, which has the last word
const COMMON = ['password', 'heslo', 'qwerty', '123456', 'letmein', 'iloveyou', 'admin', 'welcome', 'abc123']
export function passwordRules(pass, user = '') {
  const low = pass.toLowerCase(), name = user.trim().toLowerCase()
  return [
    { text: 'At least 12 characters', ok: [...pass].length >= 12 },
    { text: 'At least 6 different characters', ok: new Set(low).size >= 6 },
    { text: "Doesn't contain the username or a common password", ok: !!pass && !(name && low.includes(name)) && COMMON.reduce((s, w) => s.replaceAll(w, ''), low).length >= 6 },
  ]
}
