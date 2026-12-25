// Writes src/theme.css: Material 3 colour roles on the surfaces of kdejebus.cz (violet-tinted neutrals),
// once per accent the admin can pick in Settings. Run "bun theme.mjs" after a change (the package needs bun's module lookup).
import { writeFileSync } from 'fs'
import * as m from '@material/material-color-utilities'
// The neutral and violet tones are the ones kdejebus.cz uses
const N = { 3: '#0c0b0e', 4: '#0f0e13', 6: '#141218', 9: '#1a1820', 10: '#1d1b20', 12: '#211f26', 17: '#2b2930', 20: '#322f35', 22: '#36343b', 90: '#e6e0e9', 92: '#ece6f0', 94: '#f3edf7', 95: '#f5eff7', 96: '#f7f2fa', 98: '#fef7ff', 99: '#fbf8fd' }
const NV = { 30: '#49454f', 50: '#79747e', 60: '#938f99', 80: '#cac4d0' }
const VIOLET = { 10: '#21005d', 20: '#381e72', 30: '#4f378b', 40: '#6750a4', 50: '#7f67be', 80: '#d0bcff', 90: '#eaddff', end: '#a881fc' }
const palette = (hue, chroma) => { const p = m.TonalPalette.fromHueAndChroma(hue, chroma), t = n => m.hexFromArgb(p.tone(n)); return { 10: t(10), 20: t(20), 30: t(30), 40: t(40), 50: t(50), 80: t(80), 90: t(90), end: t(68) } }
// Green is the site's own radioactive green (#61e054) and the default
export const ACCENTS = { green: palette(143, 78), violet: VIOLET, teal: palette(194, 38), amber: palette(80, 62) }
const css = o => Object.entries(o).map(([k, v]) => `--${k}:${v}`).join(';')
const dark = { bg: N[4], surface: N[6], 'surface-container-lowest': N[3], 'surface-container-low': N[9], 'surface-container': N[12], 'surface-container-high': N[17], 'surface-container-highest': N[22],
  'on-surface': N[90], 'on-surface-variant': NV[80], outline: NV[60], 'outline-variant': NV[30], 'inverse-surface': N[90], 'inverse-on-surface': N[20],
  secondary: '#ccc2dc', 'on-secondary': '#332d41', 'secondary-container': '#4a4458', 'on-secondary-container': '#e8def8', tertiary: '#efb8c8', 'on-tertiary': '#492532', 'tertiary-container': '#633b48', 'on-tertiary-container': '#ffd8e4',
  error: '#f2b8b5', 'on-error': '#601410', 'error-container': '#8c1d18', 'on-error-container': '#f9dedc', ok: '#4ade80', 'ok-container': '#14532d', 'on-ok-container': '#bbf7d0' }
const light = { bg: N[99], surface: N[98], 'surface-container-lowest': '#ffffff', 'surface-container-low': N[96], 'surface-container': N[94], 'surface-container-high': N[92], 'surface-container-highest': N[90],
  'on-surface': N[10], 'on-surface-variant': NV[30], outline: NV[50], 'outline-variant': NV[80], 'inverse-surface': N[20], 'inverse-on-surface': N[95],
  secondary: '#625b71', 'on-secondary': '#ffffff', 'secondary-container': '#e8def8', 'on-secondary-container': '#1d192b', tertiary: '#7d5260', 'on-tertiary': '#ffffff', 'tertiary-container': '#ffd8e4', 'on-tertiary-container': '#31111d',
  error: '#b3261e', 'on-error': '#ffffff', 'error-container': '#f9dedc', 'on-error-container': '#410e0b', ok: '#15803d', 'ok-container': '#dcfce7', 'on-ok-container': '#14532d' }
const onDark = p => ({ primary: p[80], 'on-primary': p[20], 'primary-container': p[30], 'on-primary-container': p[90], 'grad-a': p[80], 'grad-b': p.end, 'on-grad': p[10] })
const onLight = p => ({ primary: p[40], 'on-primary': '#ffffff', 'primary-container': p[90], 'on-primary-container': p[10], 'grad-a': p[40], 'grad-b': p[40], 'on-grad': '#ffffff' })
let out = `/* Written by theme.mjs */\n:root{color-scheme:dark;${css(dark)}}\n:root[data-theme=light]{color-scheme:light;${css(light)}}\n`
for (const [name, p] of Object.entries(ACCENTS)) out += `:root[data-accent=${name}]{${css(onDark(p))}}\n:root[data-accent=${name}][data-theme=light]{${css(onLight(p))}}\n`
writeFileSync('src/theme.css', out)
console.log(Object.entries(ACCENTS).map(([k, p]) => `${k} ${p[80]}`).join(', '))
