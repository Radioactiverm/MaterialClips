<script>
  import { mdiPlay, mdiPause, mdiReplay, mdiVolumeHigh, mdiVolumeOff, mdiFullscreen, mdiFullscreenExit, mdiPictureInPictureBottomRight, mdiRepeat, mdiSpeedometer, mdiKeyboardOutline, mdiRewind10, mdiFastForward10 } from '@mdi/js'
  import { onDestroy } from 'svelte'
  import Icon from './Icon.svelte'
  import { dur } from './lib.js'
  // t: position in seconds, shared with the page (for "copy link at")
  let { clip, t = $bindable(0), start = 0, autoplay = false, copy, next } = $props()
  const KEYS = [['Space or K', 'Play or pause'], ['← →', 'Back or forward 5 seconds'], ['J L', 'Back or forward 10 seconds'], [', .', 'One frame back or forward'], ['↑ ↓', 'Volume'], ['M', 'Mute'], ['F', 'Full screen'], ['P', 'Picture in picture'], ['R', 'Repeat'], ['< >', 'Slower or faster'], ['0 to 9', 'Jump to a tenth of the clip'], ['C', 'Copy the link'], ['N', 'Next clip'], ['?', 'This list']]
  const SPEEDS = [.25, .5, .75, 1, 1.25, 1.5, 2]
  const store = (k, v) => { try { localStorage[k] = v } catch {} }
  const saved = (k, or) => { try { return localStorage[k] ?? or } catch { return or } }
  let v = $state(), box = $state(), help = $state(), paused = $state(true), begun = $state(false), ended = $state(false), buffering = $state(false), err = $state(''), full = $state(false)
  let vol = $state(1), muted = $state(false), loop = $state(saved('loop') === '1'), speed = $state(1), ahead = $state(0), hint = $state(null), note = $state(''), idle = $state(false), timer, noted, frame, jump = 0
  { const x = +saved('volume', 1); vol = x >= 0 && x <= 1 ? x : 1 }
  const pip = document.pictureInPictureEnabled, total = $derived(clip.duration || 0)
  $effect(() => { if (v) { v.volume = vol; store('volume', vol) } })
  $effect(() => { if (v) v.playbackRate = speed })
  $effect(() => store('loop', loop ? '1' : ''))
  // A new version of the video (after an edit) starts from the beginning
  $effect(() => { clip.share; begun = ended = false; paused = true; err = '' ; jump = start })
  function tick() { if (v && !v.paused) t = v.currentTime; frame = requestAnimationFrame(tick) }
  tick()
  onDestroy(() => { cancelAnimationFrame(frame); clearTimeout(timer); clearTimeout(noted) })
  const flash = m => { note = m; clearTimeout(noted); noted = setTimeout(() => note = '', 900) }
  const play = () => v.play().catch(() => {})
  const toggle = () => { if (v) { if (v.paused) play(); else v.pause() } }
  const seek = x => { t = Math.max(0, Math.min(total, x)); v.currentTime = t; ended = false }
  const skip = n => { seek(t + n); flash(n > 0 ? `+${n} s` : `−${-n} s`) }
  const mute = () => { if (muted || !vol) { muted = false; vol ||= 1 } else muted = true }
  const louder = n => { muted = false; vol = Math.round(Math.max(0, Math.min(1, vol + n)) * 20) / 20; flash(`Volume ${Math.round(vol * 100)}%`) }
  // iPhones can only show the video element itself in full screen
  const screen = () => document.fullscreenElement ? document.exitFullscreen() : box.requestFullscreen ? box.requestFullscreen().catch(() => {}) : v.webkitEnterFullscreen?.()
  const float = () => (document.pictureInPictureElement ? document.exitPictureInPicture() : v.requestPictureInPicture()).catch(() => {})
  const pace = n => { speed = SPEEDS[Math.max(0, Math.min(SPEEDS.length - 1, SPEEDS.indexOf(speed) + n))]; flash(`Speed ${speed}×`) }
  const step = n => { v.pause(); seek(t + n / (clip.fps || 30)) }
  const repeat = () => { loop = !loop; flash(loop ? 'Repeat on' : 'Repeat off') }
  function wake() { idle = false; clearTimeout(timer); timer = setTimeout(() => idle = true, 2500) }
  function keys(e) {
    if (!v || e.target.closest('input:not([type=range]),select,textarea,dialog') || e.ctrlKey || e.metaKey || e.altKey) return
    if (e.key === ' ' && e.target.closest('button,a')) return
    if (e.target.type === 'range' && e.key.startsWith('Arrow')) return
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key
    const f = { ' ': toggle, k: toggle, j: () => skip(-10), l: () => skip(10), ArrowLeft: () => skip(-5), ArrowRight: () => skip(5), ArrowUp: () => louder(.05), ArrowDown: () => louder(-.05),
      m: mute, f: screen, p: pip ? float : null, r: repeat, ',': () => step(-1), '.': () => step(1), '<': () => pace(-1), '>': () => pace(1), c: copy, n: next, '?': () => help.showModal() }[k] ?? (/^\d$/.test(k) ? () => seek(total * k / 10) : null)
    if (f) { e.preventDefault(); wake(); f() }
  }
  // Touch: one tap shows the controls, two taps on a side skip
  let last = 0
  function tapped(e) {
    if (e.pointerType !== 'touch') return toggle()
    const now = Date.now(), r = box.getBoundingClientRect(), x = (e.clientX - r.left) / r.width
    if (now - last < 300 && (x < .35 || x > .65)) { skip(x < .5 ? -10 : 10); last = 0; return }
    last = now
    if (!begun) return play()
    if (idle || paused) wake(); else idle = true
  }
  const point = e => { const r = e.currentTarget.getBoundingClientRect(), x = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)); hint = { x, t: x * total } }
</script>
<svelte:window onkeydown={keys} />
<svelte:document onfullscreenchange={() => full = !!document.fullscreenElement} />
<div class="player" class:hide={idle && !paused && begun} class:begun bind:this={box} style="--ar:{clip.width || 16}/{clip.height || 9};--w:{(clip.width || 16) / (clip.height || 9)}" role="group" aria-label="Video player" onpointermove={wake} onfocusin={wake}>
  <video bind:this={v} src={clip.share} poster={clip.thumb} {muted} {loop} playsinline preload="auto" onclick={tapped} ondblclick={() => { if (matchMedia('(pointer:fine)').matches) screen() }}
    onplay={() => { paused = false; begun = true; ended = false; wake() }} onpause={() => paused = true} onended={() => ended = true} onwaiting={() => buffering = true} onplaying={() => buffering = false} oncanplay={() => buffering = false} onseeked={() => t = v.currentTime}
    onprogress={() => { const b = v.buffered; for (let i = 0; i < b.length; i++) if (b.start(i) <= v.currentTime + .1) ahead = b.end(i) }}
    onloadedmetadata={() => { v.volume = vol; v.playbackRate = speed; if (jump) seek(jump); jump = 0; if (autoplay) play() }} onerror={() => err = "This video couldn't be played. Try again, or download it."}></video>
  {#if err}<p class="mid bad" role="alert">{err}</p>
  {:else if !begun || ended}<button class="mid big" onclick={() => { if (ended) seek(0); play() }} aria-label={ended ? 'Play again' : 'Play'}><Icon d={ended ? mdiReplay : mdiPlay} /></button>
  {:else if buffering}<span class="mid spin" role="status" aria-label="Loading"></span>{/if}
  {#if note}<span class="note" role="status">{note}</span>{/if}
  <div class="ctl">
    <div class="seek" role="presentation" onpointermove={point} onpointerleave={() => hint = null}>
      {#if hint}<span class="tip" style="left:clamp(24px,{hint.x * 100}%,calc(100% - 24px))">{dur(hint.t)}</span>{/if}
      <input type="range" min="0" max={total} step="0.01" value={t} oninput={e => seek(+e.target.value)} style="--p:{total ? t / total * 100 : 0}%;--q:{total ? ahead / total * 100 : 0}%" aria-label="Position" aria-valuetext="{dur(t)} of {dur(total)}" />
    </div>
    <div class="line">
      <button class="icon" onclick={toggle} aria-label={paused ? 'Play' : 'Pause'}><Icon d={paused ? mdiPlay : mdiPause} /></button>
      <button class="icon s" onclick={() => skip(-10)} aria-label="Back 10 seconds"><Icon d={mdiRewind10} /></button><button class="icon s" onclick={() => skip(10)} aria-label="Forward 10 seconds"><Icon d={mdiFastForward10} /></button>
      <button class="icon" onclick={mute} aria-label={muted || !vol ? 'Unmute' : 'Mute'}><Icon d={muted || !vol ? mdiVolumeOff : mdiVolumeHigh} /></button>
      <input class="vol" type="range" min="0" max="1" step="0.01" bind:value={vol} oninput={() => muted = false} style="--p:{(muted ? 0 : vol) * 100}%;--q:0%" aria-label="Volume" aria-valuetext="{Math.round(vol * 100)}%" />
      <span class="time">{dur(t)} / {dur(total)}</span>
      <div class="grow"></div>
      <button class="icon" class:on={loop} onclick={repeat} aria-label="Repeat" aria-pressed={loop} title="Repeat (R)"><Icon d={mdiRepeat} /></button>
      <label class="icon sp" title="Speed"><Icon d={mdiSpeedometer} />{#if speed !== 1}<b>{speed}×</b>{/if}<select bind:value={speed} aria-label="Speed">{#each SPEEDS as x (x)}<option value={x}>{x === 1 ? 'Normal' : x + '×'}</option>{/each}</select></label>
      <button class="icon k" onclick={() => help.showModal()} aria-label="Keyboard shortcuts" title="Keyboard shortcuts (?)"><Icon d={mdiKeyboardOutline} /></button>
      {#if pip}<button class="icon k" onclick={float} aria-label="Picture in picture" title="Picture in picture (P)"><Icon d={mdiPictureInPictureBottomRight} /></button>{/if}
      <button class="icon" onclick={screen} aria-label={full ? 'Leave full screen' : 'Full screen'} title="Full screen (F)"><Icon d={full ? mdiFullscreenExit : mdiFullscreen} /></button>
    </div>
  </div>
</div>
<dialog bind:this={help}><h2>Keyboard shortcuts</h2><dl>{#each KEYS as [k, what] (k)}<dt>{k}</dt><dd>{what}</dd>{/each}</dl><div class="row"><button class="btn tonal" onclick={() => help.close()}>Close</button></div></dialog>
<style>
  .player{position:relative;border-radius:20px;overflow:hidden;background:var(--video);aspect-ratio:var(--ar);width:min(100%,calc(78vh * var(--w)));margin:0 auto;color:var(--on-label);user-select:none}
  .player:fullscreen{border-radius:0;width:100%;height:100%}.hide{cursor:none}
  video{width:100%;height:100%;display:block;object-fit:contain}
  .mid{position:absolute;left:50%;top:50%;translate:-50% -50%}
  .bad{padding:14px 20px;border-radius:16px;background:color-mix(in srgb,var(--label) 85%,transparent);font-weight:500;text-align:center;width:max-content;max-width:88%}
  .big{display:grid;place-items:center;width:84px;height:84px;border-radius:50%;background:var(--grad);color:var(--on-grad);box-shadow:var(--lift);transition:scale .2s var(--ease)}.big:hover{scale:1.06}.big :global(svg){width:44px;height:44px}
  .spin{width:52px;height:52px;border-radius:50%;border:5px solid rgb(255 255 255/.25);border-top-color:var(--on-label);animation:spin .9s linear infinite;pointer-events:none}@keyframes spin{to{rotate:1turn}}
  .note{position:absolute;left:50%;top:14%;translate:-50% 0;padding:8px 16px;border-radius:18px;background:color-mix(in srgb,var(--label) 80%,transparent);font-weight:600;font-variant-numeric:tabular-nums;pointer-events:none}
  .ctl{position:absolute;inset:auto 0 0;padding:56px 14px 8px;background:linear-gradient(transparent,rgb(0 0 0/.8));transition:opacity .2s,visibility .2s}
  .hide .ctl,.player:not(.begun) .ctl{opacity:0;visibility:hidden}.player:not(.begun):focus-within .ctl{opacity:1;visibility:visible}
  .line{display:flex;align-items:center;gap:2px}.ctl .icon{color:var(--on-label)}.ctl .icon.on{color:var(--grad-a)}
  .ctl :focus-visible{outline-color:var(--on-label)}
  .time{margin-left:12px;font-variant-numeric:tabular-nums;font-weight:600;white-space:nowrap}
  .seek{position:relative;padding:0 8px}.seek input{--c:var(--grad-a)}
  .ctl input::-webkit-slider-runnable-track{height:6px;background:linear-gradient(90deg,var(--c) var(--p),rgb(255 255 255/.5) var(--p) max(var(--p),var(--q)),rgb(255 255 255/.25) max(var(--p),var(--q)))}
  .ctl input::-moz-range-track{height:6px;background:linear-gradient(90deg,var(--c) var(--p),rgb(255 255 255/.5) var(--p) max(var(--p),var(--q)),rgb(255 255 255/.25) max(var(--p),var(--q)))}
  .ctl input::-webkit-slider-thumb{width:16px;height:16px;margin-top:-5px;border-radius:50%;background:var(--on-label)}.ctl input::-moz-range-thumb{width:16px;height:16px;border-radius:50%;background:var(--on-label)}
  .tip{position:absolute;bottom:100%;translate:-50% 0;padding:3px 9px;border-radius:8px;background:color-mix(in srgb,var(--label) 90%,transparent);font-weight:600;font-size:13px;font-variant-numeric:tabular-nums;pointer-events:none}
  input.vol{width:84px;--c:var(--on-label)}
  .sp{cursor:pointer}.sp b{position:absolute;right:0;bottom:2px;font-size:10px;line-height:14px;padding:0 4px;border-radius:7px;background:var(--grad-a);color:var(--on-grad)}
  .sp select{position:absolute;inset:0;opacity:0;cursor:pointer;width:100%}.sp:focus-within{outline:3px solid var(--on-label)}.sp option{color:var(--on-surface);background:var(--surface-container-high)}
  dl{display:grid;grid-template-columns:auto 1fr;gap:10px 20px;margin:0 0 20px}dt{font-weight:600;white-space:nowrap}dd{margin:0;color:var(--on-surface-variant)}
  @media(max-width:760px){.k,.s,input.vol{display:none}.time{margin-left:4px}}
  @media(max-width:639px){.player{border-radius:0;width:100%;max-height:70vh}.big{width:68px;height:68px}.ctl{padding:40px 6px 4px}}
</style>
