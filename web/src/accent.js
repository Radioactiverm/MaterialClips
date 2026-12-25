// The seven accent roles for dark and light, from tones of one colour. Used by theme.mjs for the built-in accents
// and by Settings for the admin's own colour. (The package needs a bundler's or bun's module lookup, not plain node.)
import { Hct, TonalPalette, argbFromHex, hexFromArgb } from '@material/material-color-utilities'
export const palette = (hue, chroma) => { const p = TonalPalette.fromHueAndChroma(hue, chroma); return n => hexFromArgb(p.tone(n)) }
export const onDark = (t, main = t(80), end = t(68)) => ({ primary: main, 'on-primary': t(20), 'primary-container': t(30), 'on-primary-container': t(90), 'grad-a': main, 'grad-b': end, 'on-grad': t(10) })
export const onLight = (t, main = t(40)) => ({ primary: main, 'on-primary': '#ffffff', 'primary-container': t(90), 'on-primary-container': t(10), 'grad-a': main, 'grad-b': main, 'on-grad': '#ffffff' })
/** Keeps the chosen colour exactly, except where links in it would be hard to read: then it gets lighter (dark theme) or darker (light theme). */
export function ownAccent(hex) {
  const c = Hct.fromInt(argbFromHex(hex)), t = palette(c.hue, c.chroma)
  const tone = Math.max(c.tone, 50), day = Math.min(c.tone, 54), ink = tone < 65 ? { 'on-primary': t(5), 'on-grad': t(5) } : {}
  return { dark: { ...onDark(t, tone > c.tone ? t(tone) : hex, t(Math.max(tone - 12, 50))), ...ink }, light: onLight(t, day < c.tone ? t(day) : hex) }
}
