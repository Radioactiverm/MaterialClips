// Puts the admin's logo and colours on the page. The server writes the same into the HTML, so nothing flashes on load.
const NAMED = ['green', 'violet', 'teal', 'amber']
/** Like css() in server/app/settings.py */
export const css = colors => ['dark', 'light'].map(m => {
  const v = Object.entries(colors[m] ?? {}).map(([k, c]) => `--${k}:${c}`).join(';')
  return v && `:root:root[data-accent][data-theme=${m}]{${v}}`
}).join('')
export function paint({ accent, colors, hues, icon }) {
  const d = document.documentElement
  d.dataset.accent = NAMED.includes(accent) ? accent : 'green'
  if (hues) delete d.dataset.hues; else d.dataset.hues = 'off'
  let s = document.getElementById('look')
  if (!s) { s = document.createElement('style'); s.id = 'look'; document.head.append(s) }
  s.textContent = css(colors)
  const tab = document.querySelector('link[rel=icon]')
  if (icon && tab && tab.getAttribute('href') !== icon) tab.href = icon
}
/** Every colour, by what it is on the page. The names are the ones in theme.mjs. */
export const GROUPS = [
  ['Accent', { primary: 'Links, icons and sliders', 'on-primary': 'Marks on that colour', 'grad-a': 'Buttons, left side', 'grad-b': 'Buttons, right side', 'on-grad': 'Text on buttons', 'primary-container': 'Selected item', 'on-primary-container': 'Text on selected item' }],
  ['Backgrounds', { bg: 'Page', surface: 'Side menu', 'surface-container-low': 'Search, chips and fields', 'surface-container': 'Panels', 'surface-container-high': 'Quiet buttons and dialogs', 'surface-container-highest': 'Switches and bars' }],
  ['Text and lines', { 'on-surface': 'Text', 'on-surface-variant': 'Quiet text', outline: 'Field borders', 'outline-variant': 'Lines' }],
  ['On pictures and videos', { label: 'Labels', 'on-label': 'Text and player buttons', 'label-public': '“Public” label', video: 'Bars around a video' }],
  ['Messages', { ok: 'Public and done', error: 'Errors and deleting', 'error-container': 'Failed clip, muted track', 'on-error-container': 'Text on failed clip', 'secondary-container': 'Clip in progress', 'on-secondary-container': 'Text on clip in progress', 'tertiary-container': 'Sharing warning', 'on-tertiary-container': 'Text on sharing warning', 'inverse-surface': 'Short notices', 'inverse-on-surface': 'Text on short notices' }],
  ['Sound tracks', { 'track-mic': 'Microphone', 'track-discord': 'Discord', secondary: 'Browser and sound wave', tertiary: 'Other sounds' }],
]
export const LABELS = Object.assign({}, ...GROUPS.map(g => g[1]))
export const ACCENT_ROLES = Object.keys(GROUPS[0][1])
// What is read on what
const PAIRS = [['on-surface', 'bg'], ['on-surface', 'surface'], ['on-surface', 'surface-container-low'], ['on-surface', 'surface-container'], ['on-surface', 'surface-container-high'], ['on-surface-variant', 'bg'], ['on-surface-variant', 'surface-container'],
  ['primary', 'bg'], ['on-grad', 'grad-a'], ['on-grad', 'grad-b'], ['on-primary', 'primary'], ['on-primary-container', 'primary-container'], ['on-label', 'label'], ['label-public', 'label'], ['error', 'surface-container'],
  ['on-error-container', 'error-container'], ['on-secondary-container', 'secondary-container'], ['on-tertiary-container', 'tertiary-container'], ['inverse-on-surface', 'inverse-surface']]
const light = hex => { const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b }
export const contrast = (a, b) => { const [x, y] = [light(a), light(b)].sort((m, n) => n - m); return (x + .05) / (y + .05) }
/** -> [[text role, background role]] that are hard to read (the limit for large text and icons is 3:1) */
export const unreadable = all => PAIRS.filter(([a, b]) => contrast(all[a], all[b]) < 3)
/** '3366FF', '#36f' -> '#3366ff', or null */
export function hexOf(text) {
  const t = text.trim().replace(/^#/, '').toLowerCase()
  return /^[0-9a-f]{6}$/.test(t) ? '#' + t : /^[0-9a-f]{3}$/.test(t) ? '#' + [...t].map(c => c + c).join('') : null
}
/** Any picture the browser can open -> a square PNG (data URL), 512 pixels, nothing cut off */
export async function squarePng(file) {
  const bad = new Error("Your browser can't open this file as a picture. Try a PNG, JPG, WebP or SVG.")
  const src = await new Promise((done, no) => { const r = new FileReader(); r.onload = () => done(r.result); r.onerror = () => no(bad); r.readAsDataURL(file) })
  const img = new Image()
  await new Promise((done, no) => { img.onload = done; img.onerror = () => no(bad); img.src = src })
  const w = img.naturalWidth || 512, h = img.naturalHeight || 512, k = 512 / Math.max(w, h), c = document.createElement('canvas')
  c.width = c.height = 512
  const g = c.getContext('2d')
  g.imageSmoothingQuality = 'high'
  g.drawImage(img, (512 - w * k) / 2, (512 - h * k) / 2, w * k, h * k)
  try { return c.toDataURL('image/png') } catch { throw bad }
}
