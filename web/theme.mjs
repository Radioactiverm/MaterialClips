// Writes src/theme.css and src/theme.js: Material 3 colour roles on near-black surfaces with a hint of violet,
// once per accent the admin can pick in Settings. Run "bun theme.mjs" after a change (the colour package needs bun's module lookup).
// A new role also goes into ROLES in server/app/settings.py and into GROUPS in src/look.js.
import { writeFileSync } from 'fs'
import { onDark, onLight, palette } from './src/accent.js'
const N = { 4: '#0f0e13', 6: '#141218', 9: '#1a1820', 10: '#1d1b20', 12: '#211f26', 17: '#2b2930', 20: '#322f35', 22: '#36343b', 90: '#e6e0e9', 92: '#ece6f0', 94: '#f3edf7', 95: '#f5eff7', 96: '#f7f2fa', 98: '#fef7ff', 99: '#fbf8fd' }
const NV = { 30: '#49454f', 50: '#79747e', 60: '#938f99', 80: '#cac4d0' }
const VIOLET = { 10: '#21005d', 20: '#381e72', 30: '#4f378b', 40: '#6750a4', 68: '#a881fc', 80: '#d0bcff', 90: '#eaddff' }
// Green is the site's own radioactive green (#61e054) and the default
const TONES = { green: palette(143, 78), violet: n => VIOLET[n], teal: palette(194, 38), amber: palette(80, 62) }
// On top of thumbnails and videos, the same in both themes
const pictures = { label: '#0f0e13', 'on-label': '#ffffff', 'label-public': '#86efac', video: '#000000' }
const dark = { bg: N[4], surface: N[6], 'surface-container-low': N[9], 'surface-container': N[12], 'surface-container-high': N[17], 'surface-container-highest': N[22],
  'on-surface': N[90], 'on-surface-variant': NV[80], outline: NV[60], 'outline-variant': NV[30], ...pictures,
  ok: '#4ade80', error: '#f2b8b5', 'error-container': '#8c1d18', 'on-error-container': '#f9dedc', 'secondary-container': '#4a4458', 'on-secondary-container': '#e8def8',
  'tertiary-container': '#633b48', 'on-tertiary-container': '#ffd8e4', 'inverse-surface': N[90], 'inverse-on-surface': N[20],
  'track-mic': '#f2b8b5', 'track-discord': '#8ca1ff', secondary: '#ccc2dc', tertiary: '#efb8c8' }
const light = { bg: N[99], surface: N[98], 'surface-container-low': N[96], 'surface-container': N[94], 'surface-container-high': N[92], 'surface-container-highest': N[90],
  'on-surface': N[10], 'on-surface-variant': NV[30], outline: NV[50], 'outline-variant': NV[80], ...pictures,
  ok: '#15803d', error: '#b3261e', 'error-container': '#f9dedc', 'on-error-container': '#410e0b', 'secondary-container': '#e8def8', 'on-secondary-container': '#1d192b',
  'tertiary-container': '#ffd8e4', 'on-tertiary-container': '#31111d', 'inverse-surface': N[20], 'inverse-on-surface': N[95],
  'track-mic': '#b3261e', 'track-discord': '#5865f2', secondary: '#625b71', tertiary: '#7d5260' }
const css = o => Object.entries(o).map(([k, v]) => `--${k}:${v}`).join(';')
const accents = Object.fromEntries(Object.entries(TONES).map(([k, t]) => [k, { dark: onDark(t), light: onLight(t) }]))
let out = `/* Written by theme.mjs */\n:root{color-scheme:dark;${css(dark)}}\n:root[data-theme=light]{color-scheme:light;${css(light)}}\n`
for (const [name, a] of Object.entries(accents)) out += `:root[data-accent=${name}]{${css(a.dark)}}\n:root[data-accent=${name}][data-theme=light]{${css(a.light)}}\n`
writeFileSync('src/theme.css', out)
writeFileSync('src/theme.js', `// Written by theme.mjs\nexport const BASE = ${JSON.stringify({ dark, light })}\nexport const ACCENTS = ${JSON.stringify(accents)}\n`)
console.log(Object.entries(accents).map(([k, a]) => `${k} ${a.dark.primary}`).join(', '))
