<script>
  import { mdiPlay, mdiPause, mdiMicrophone, mdiGamepadVariantOutline, mdiForumOutline, mdiWeb, mdiMonitorSpeaker, mdiVolumeHigh, mdiContentSaveOutline, mdiRestore, mdiRayStartArrow, mdiRayEndArrow, mdiImageOutline } from '@mdi/js'
  import { onDestroy, onMount, untrack } from 'svelte'
  import Icon from './Icon.svelte'
  import Timeline from './Timeline.svelte'
  import { Mixer } from './engine.js'
  import { api, tenth } from './lib.js'
  let { clip, games, close, saved, say } = $props()
  const c = untrack(() => clip), total = c.full_duration, stems = c.tracks.filter(x => !x.is_mix), one = stems.length === 1
  const ICONS = { mic: mdiMicrophone, game: mdiGamepadVariantOutline, discord: mdiForumOutline, browser: mdiWeb, other: mdiMonitorSpeaker }
  let form = $state({ title: c.title, game: c.game, tags: c.tags.join(', ') })
  let a = $state(c.trim?.[0] ?? 0), b = $state(c.trim?.[1] ?? total), thumb = $state(c.thumb_at)
  let rows = $state(stems.map(s => { const g = c.mix ? c.mix[s.idx] ?? 0 : 1; return { idx: s.idx, vol: g || 1, mute: !g, solo: false } }))
  let v = $state(), t = $state(untrack(() => a)), paused = $state(true), levels = $state([]), buffers = $state.raw(null), err = $state(''), busy = $state(false), mixer, raf
  const soloed = $derived(rows.some(r => r.solo)), gains = $derived(rows.map(r => (soloed ? r.solo : !r.mute) ? r.vol : 0))
  const near = (x, y) => Math.abs(x - y) < .005
  const mixNew = $derived(gains.every(g => near(g, 1)) ? null : Object.fromEntries(rows.map((r, i) => [r.idx, gains[i]])))
  const mixOld = c.mix ? stems.map(s => c.mix[s.idx] ?? 0) : stems.map(() => 1)
  const trimmed = $derived(a > .05 || b < total - .05), was = [c.trim?.[0] ?? 0, c.trim?.[1] ?? total]
  const media = $derived({ ...(gains.some((g, i) => !near(g, mixOld[i])) && { gains: mixNew }), ...((!near(a, was[0]) || !near(b, was[1])) && { trim: trimmed ? [a, b] : null }), ...(thumb !== c.thumb_at && { thumb_at: thumb }) })
  const words = $derived(form.tags.split(',').map(s => s.trim()).filter(Boolean))
  const text = $derived({ ...(form.title.trim() !== c.title && { title: form.title }), ...(form.game.trim() !== c.game && { game: form.game }), ...(words.join() !== c.tags.join() && { tags: words }) })
  const dirty = $derived(Object.keys(media).length + Object.keys(text).length > 0)
  onMount(() => {
    if (stems.length) { mixer = new Mixer(v, stems, total); mixer.setMaster(1); gains.forEach((g, i) => mixer.setGain(i, g)); mixer.load().then(() => buffers = mixer.buffers ?? null).catch(e => err = e.message) }
    tick()
  })
  onDestroy(() => { cancelAnimationFrame(raf); mixer?.destroy() })
  $effect(() => gains.forEach((g, i) => mixer?.setGain(i, g)))
  function tick() {
    if (v && !v.paused) { t = v.currentTime; if (mixer) levels = rows.map((_, i) => mixer.level(i)); stop() }
    else if (levels.some(Boolean)) levels = rows.map(() => 0)
    raf = requestAnimationFrame(tick)
  }
  // Also runs on timeupdate, because browsers slow down animation frames when the window is in the background
  const stop = () => { if (!v.paused && v.currentTime >= b - .02) { v.pause(); seek(a) } }
  const seek = x => { t = Math.max(0, Math.min(total, x)); if (v) v.currentTime = Math.min(t, total - .03) }
  function toggle() { if (!v.paused) return v.pause(); if (t < a - .02 || t >= b - .1) seek(a); v.play().catch(() => {}) }
  const from = () => { if (t < b - .5) a = t; else say('The start has to be before the end') }
  const till = () => { if (t > a + .5) b = t; else say('The end has to be after the start') }
  function keys(e) {
    if (e.target.closest('input:not([type=range]),select,textarea,dialog') || e.ctrlKey || e.metaKey || e.altKey) return
    if (e.key === ' ' && e.target.closest('button,a')) return
    const f = { ' ': toggle, k: toggle, i: from, o: till, ArrowLeft: () => seek(t - 1), ArrowRight: () => seek(t + 1), ',': () => seek(t - 1 / (c.fps || 30)), '.': () => seek(t + 1 / (c.fps || 30)) }[e.key]
    if (f && !(e.target.type === 'range' && e.key.startsWith('Arrow'))) { e.preventDefault(); f() }
  }
  async function save(e) {
    e.preventDefault(); if (!dirty) return close(); busy = true
    try {
      if (Object.keys(text).length) await api('/clips/' + c.code, { method: 'PATCH', json: text })
      if (Object.keys(media).length) await api(`/clips/${c.code}/mix`, { json: media })
      saved(Object.keys(media).length > 0)
    } catch (x) { say(x.message); busy = false }
  }
</script>
<svelte:window onkeydown={keys} onbeforeunload={e => { if (dirty) e.preventDefault() }} />
<form class="ed" onsubmit={save}>
  <header><h1>Edit clip</h1><button type="button" class="btn text" onclick={close}>Cancel</button><button class="btn filled" disabled={busy || !dirty}><Icon d={mdiContentSaveOutline} />{busy ? 'Saving…' : 'Save changes'}</button></header>
  <section>
    <video bind:this={v} src={c.video} muted playsinline preload="auto" style="--ar:{c.width || 16}/{c.height || 9}" onclick={toggle} ontimeupdate={stop} onloadedmetadata={() => seek(t)} onplay={() => paused = false} onpause={() => paused = true} onended={() => seek(a)} onerror={() => err = "This video couldn't be played."}></video>
    {#if err}<p class="err" role="alert">{err}</p>{/if}
    <div class="card">
      <div class="ctl"><button type="button" class="play" onclick={toggle} aria-label={paused ? 'Play' : 'Pause'}><Icon d={paused ? mdiPlay : mdiPause} /></button>
        <span class="time">{tenth(t)}</span><div class="grow"></div>
        <button type="button" class="btn tonal" onclick={from} title="Shortcut: I"><Icon d={mdiRayStartArrow} />Start here</button><button type="button" class="btn tonal" onclick={till} title="Shortcut: O"><Icon d={mdiRayEndArrow} />End here</button></div>
      <Timeline src={c.video} {total} bind:a bind:b {t} seek={x => { if (!v.paused) v.pause(); seek(x) }} {buffers} {gains} least={Math.min(.5, total)} />
      <div class="info"><span><b>{tenth(b - a)}</b>{trimmed ? ` of ${tenth(total)}, from ${tenth(a)} to ${tenth(b)}` : ', the full recording'}</span><div class="grow"></div>
        {#if trimmed}<button type="button" class="btn text" onclick={() => { a = 0; b = total }}><Icon d={mdiRestore} />Remove trim</button>{/if}</div>
    </div>
    <div class="card det">
      <label class="field">Title<input bind:value={form.title} maxlength="200" required /></label>
      <div class="two"><label class="field">Game<input bind:value={form.game} maxlength="80" list="egames" required /></label><label class="field">Tags, separated by commas<input bind:value={form.tags} /></label></div>
      <datalist id="egames">{#each games as g (g.name)}<option value={g.name}></option>{/each}</datalist>
      <div class="info"><button type="button" class="btn tonal" onclick={() => { thumb = Math.round(t * 1000) / 1000; say('This frame will be the thumbnail once you save') }}><Icon d={mdiImageOutline} />Use this frame as thumbnail</button>{#if thumb !== null}<span>Thumbnail at {tenth(thumb)}</span><button type="button" class="btn text" onclick={() => thumb = null}>Automatic</button>{/if}</div>
    </div>
  </section>
  {#if stems.length}
    <aside>
      <h2>Volume</h2>
      {#each rows as r, i (r.idx)}
        {@const s = stems[i]}
        <div class="track k-{one ? 'all' : s.kind}" class:off={!gains[i]}>
          <div class="head"><span class="ic"><Icon d={one ? mdiVolumeHigh : ICONS[s.kind] ?? ICONS.other} /></span><div class="nm"><b>{one ? 'All sound' : s.label}</b>{#if s.silent}<small>No sound recorded</small>{/if}</div>
            <button type="button" class="tb" class:on={r.mute} aria-pressed={r.mute} onclick={() => r.mute = !r.mute} aria-label="Mute {one ? 'all sound' : s.label}">Mute</button>
            {#if !one}<button type="button" class="tb solo" class:on={r.solo} aria-pressed={r.solo} onclick={() => r.solo = !r.solo} aria-label="Solo {s.label}">Solo</button>{/if}</div>
          <div class="sl"><input type="range" min="0" max="2" step="0.01" bind:value={r.vol} ondblclick={() => r.vol = 1} style="--p:{r.vol * 50}%" aria-label="{one ? 'Overall' : s.label} volume" aria-valuetext="{Math.round(r.vol * 100)}%" /><output>{Math.round(r.vol * 100)}%</output></div>
          <div class="lv"><i style="transform:scaleX({Math.min(1, Math.sqrt(levels[i] || 0))})"></i></div>
        </div>
      {/each}
      {#if mixNew}<button type="button" class="btn text" onclick={() => rows.forEach(r => { r.vol = 1; r.mute = r.solo = false })}><Icon d={mdiRestore} />Reset volume</button>{/if}
      <p class="note">{one ? 'Game, microphone and Discord were recorded together in this clip, so they can only be changed together.' : 'Everyone hears the volumes you save. The original recording is kept.'}</p>
    </aside>
  {/if}
</form>
<style>
  .ed{display:grid;grid-template-columns:minmax(0,1fr) 380px;gap:16px 24px;align-items:start}
  header{grid-column:1/-1;display:flex;align-items:center;gap:8px;position:sticky;top:0;z-index:8;background:var(--bg);padding:12px 0}
  h1{flex:1;font-size:28px;line-height:36px;font-weight:600}
  section{display:grid;gap:16px;min-width:0}section:last-child{grid-column:1/-1}
  video{width:100%;display:block;background:var(--video);border-radius:20px;aspect-ratio:var(--ar);max-height:56vh;object-fit:contain;cursor:pointer}
  .card{background:var(--surface-container);border:var(--line);border-radius:28px;padding:20px;display:grid;gap:18px;min-width:0}
  .ctl,.info{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.info{color:var(--on-surface-variant)}.info b{color:var(--on-surface);font-weight:600}
  .play{display:grid;place-items:center;width:64px;height:48px;border-radius:24px;background:var(--grad);color:var(--on-grad)}
  .time{margin-left:8px;font-size:18px;font-weight:600;font-variant-numeric:tabular-nums}
  .two{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  aside{display:grid;gap:8px;background:var(--surface-container);border:var(--line);border-radius:28px;padding:20px 16px}
  h2{font-size:22px;line-height:28px;font-weight:600;padding:0 8px 8px}
  .track{background:var(--surface-container-high);border-radius:16px;padding:12px 16px 14px;--k:var(--primary)}.k-mic{--k:var(--track-mic)}.k-discord{--k:var(--track-discord)}.k-browser{--k:var(--secondary)}.k-other{--k:var(--tertiary)}
  .track.off .ic,.track.off .nm,.track.off .sl{opacity:.45}
  .head{display:flex;align-items:center;gap:8px}.ic{color:var(--k)}
  .nm{flex:1;min-width:0;display:grid}.nm b{font-weight:500;font-size:16px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.nm small{color:var(--on-surface-variant)}
  .tb{height:32px;padding:0 12px;border-radius:16px;background:var(--surface-container-highest);color:var(--on-surface-variant);font-weight:600}
  .tb.on{background:var(--error-container);color:var(--on-error-container)}.tb.solo.on{background:var(--primary);color:var(--on-primary)}
  .sl{display:flex;align-items:center;gap:12px;margin-top:8px}output{width:42px;text-align:right;font-variant-numeric:tabular-nums;color:var(--on-surface-variant)}
  .sl input{--c:var(--k);--b:color-mix(in srgb,var(--k) 28%,transparent)}
  .lv{height:4px;border-radius:2px;background:var(--surface-container-highest);overflow:hidden;margin-top:6px}.lv i{display:block;height:100%;background:var(--k);transform-origin:left;transform:scaleX(0)}
  .note{color:var(--on-surface-variant);font-size:12px;line-height:16px;padding:4px 8px 0}
  @media(max-width:1240px){.ed{grid-template-columns:minmax(0,1fr)}}
  @media(max-width:639px){video{border-radius:20px}.card{padding:16px 12px;border-radius:24px}.two{grid-template-columns:1fr}h1{font-size:22px;line-height:28px}.ctl .btn{padding:0 16px}.ctl .grow{flex-basis:100%;height:0}.ctl .btn{flex:1}}
</style>
