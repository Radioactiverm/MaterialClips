<script>
  // Trim bar: film strip, waveform, two handles and the playhead. Times are seconds in the full recording.
  import { onDestroy } from 'svelte'
  import { tenth } from './lib.js'
  let { src, total, a = $bindable(), b = $bindable(), t, seek, buffers, gains, least = .5 } = $props()
  let bar = $state(), film = $state(), wave = $state(), hold = $state(''), dead = false
  const N = 14, W = 700
  onDestroy(() => dead = true)
  $effect(() => { if (film) strip(film) })
  async function strip(cv) {
    const f = document.createElement('video'), g = cv.getContext('2d'); f.muted = true; f.preload = 'auto'; f.src = src
    const once = n => new Promise((ok, no) => { f.addEventListener(n, ok, { once: true }); f.addEventListener('error', no, { once: true }) })
    try {
      await once('loadeddata')
      const w = cv.width / N, k = Math.max(w / f.videoWidth, cv.height / f.videoHeight), sw = w / k, sh = cv.height / k
      for (let i = 0; i < N && !dead; i++) { const s = once('seeked'); f.currentTime = Math.min(total - .05, (i + .5) / N * total); await s; g.drawImage(f, (f.videoWidth - sw) / 2, (f.videoHeight - sh) / 2, sw, sh, i * w, 0, w + 1, cv.height) }
    } catch {} finally { f.removeAttribute('src'); f.load() }
  }
  const peaks = $derived(buffers?.map(x => { const d = x.getChannelData(0), n = d.length / W, p = new Float32Array(W); for (let i = 0; i < W; i++) { let m = 0; for (let j = i * n | 0, e = Math.min(d.length, (i + 1) * n | 0); j < e; j += 4) m = Math.max(m, Math.abs(d[j])); p[i] = m } return p }))
  // The waveform follows the volume sliders
  $effect(() => {
    if (!wave) return; const g = wave.getContext('2d'), h = wave.height; g.clearRect(0, 0, W, h); if (!peaks) return
    g.fillStyle = getComputedStyle(wave).color
    for (let i = 0; i < W; i += 3) { const y = Math.max(2, Math.sqrt(Math.min(1, peaks.reduce((s, p, k) => s + p[i] * gains[k], 0))) * h); g.fillRect(i, (h - y) / 2, 2, y) }
  })
  const at = e => { const r = bar.getBoundingClientRect(); return Math.max(0, Math.min(total, (e.clientX - r.left) / r.width * total)) }
  function set(k, x) { if (k === 'a') a = Math.max(0, Math.min(x, b - least)); else b = Math.min(total, Math.max(x, a + least)); seek(k === 'a' ? a : Math.max(a, b - .05)) }
  function down(e) { if (e.button) return; const k = e.target.closest('[data-h]')?.dataset.h ?? 'p'; hold = k; bar.setPointerCapture(e.pointerId); if (k === 'p') seek(at(e)) }
  function move(e) { if (hold === 'p') seek(at(e)); else if (hold) set(hold, at(e)) }
  function key(e, k) { const s = { ArrowLeft: -.1, ArrowDown: -.1, ArrowRight: .1, ArrowUp: .1, PageDown: -1, PageUp: 1 }[e.key]; const x = s ? (k === 'a' ? a : b) + s * (e.shiftKey ? 10 : 1) : e.key === 'Home' ? 0 : e.key === 'End' ? total : null; if (x === null) return; e.preventDefault(); e.stopPropagation(); set(k, x) }
  const pc = x => x / total * 100 + '%'
</script>
<!-- svelte-ignore a11y_no_static_element_interactions -->
<div class="bar" class:hold bind:this={bar} onpointerdown={down} onpointermove={move} onpointerup={() => hold = ''} onpointercancel={() => hold = ''}>
  <div class="pic"><canvas bind:this={film} width="1400" height="104"></canvas><canvas class="wv" bind:this={wave} width={W} height="44"></canvas></div>
  <i class="dim" style="left:0;width:{pc(a)}"></i><i class="dim" style="right:0;width:{pc(total - b)}"></i>
  <div class="sel" style="left:{pc(a)};right:{pc(total - b)}"></div>
  {#each [['a', a, 'Start', 0, b - least], ['b', b, 'End', a + least, total]] as [k, x, name, lo, hi] (k)}
    <div class="h {k}" data-h={k} style="left:{pc(x)}" role="slider" tabindex="0" aria-label="{name} of the clip" aria-valuemin={lo} aria-valuemax={hi} aria-valuenow={x} aria-valuetext={tenth(x)} onkeydown={e => key(e, k)}><b></b>{#if hold === k}<span>{tenth(x)}</span>{/if}</div>
  {/each}
  <i class="ph" style="left:{pc(Math.min(t, total))}"></i>
</div>
<style>
  .bar{position:relative;height:100px;margin:0 16px;touch-action:none;cursor:pointer;user-select:none}
  .pic{position:absolute;inset:0;border-radius:12px;overflow:hidden;background:var(--surface-container-highest);display:grid;grid-template-rows:52px 48px}
  canvas{width:100%;height:100%;display:block}.wv{padding:4px 0;color:var(--secondary);box-sizing:border-box}
  .dim{position:absolute;top:0;bottom:0;background:color-mix(in srgb,var(--surface-container) 80%,transparent)}
  .sel{position:absolute;top:0;bottom:0;border-block:4px solid var(--primary);pointer-events:none}
  .h{position:absolute;top:0;bottom:0;width:16px;background:var(--primary);display:grid;place-items:center;cursor:ew-resize;touch-action:none}
  .h::before{content:'';position:absolute;inset:0 -10px}
  .h.a{translate:-100% 0;border-radius:12px 0 0 12px}.h.b{border-radius:0 12px 12px 0}
  .h b{width:3px;height:28px;border-radius:2px;background:var(--on-primary)}
  .h span{position:absolute;bottom:calc(100% + 8px);background:var(--inverse-surface);color:var(--inverse-on-surface);padding:4px 10px;border-radius:8px;font-weight:500;font-variant-numeric:tabular-nums}
  .ph{position:absolute;top:-6px;bottom:-6px;width:3px;margin-left:-1.5px;border-radius:2px;background:var(--on-surface);box-shadow:0 0 0 1px var(--surface);pointer-events:none}
</style>
