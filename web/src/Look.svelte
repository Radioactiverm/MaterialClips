<script>
  import { onDestroy, untrack } from 'svelte'
  import { mdiCheck, mdiEyedropper, mdiImagePlusOutline, mdiImageOffOutline, mdiRadioactive, mdiRestore, mdiWeatherNight, mdiWeatherSunny } from '@mdi/js'
  import Icon from './Icon.svelte'
  import { api } from './lib.js'
  import { ACCENT_ROLES, GROUPS, LABELS, hexOf, paint, squarePng, unreadable } from './look.js'
  import { ownAccent } from './accent.js'
  import { ACCENTS, BASE } from './theme.js'
  let { start, theme, flip, changed, again, showLogo, say } = $props()
  const NAMES = { green: 'Green', violet: 'Violet', teal: 'Teal', amber: 'Amber' }, MODES = ['dark', 'light']
  const standard = accent => { const a = ACCENTS[accent] ?? ownAccent(accent); return { dark: { ...BASE.dark, ...a.dark }, light: { ...BASE.light, ...a.light } } }
  const picture = v => v === 'default' || v === 'none' ? null : v
  // own: colours picked one by one. They sit on top of what the accent brings along.
  const read = s => { const std = standard(s.accent); return { accent: s.accent, hues: s.hues, logo: picture(s.logo) ? 'own' : s.logo, pic: picture(s.logo),
    own: Object.fromEntries(MODES.map(m => [m, Object.fromEntries(Object.entries(s.colors[m]).filter(([k, v]) => std[m][k] !== v))])) } }
  let saved = $state.raw(untrack(() => start)), d = $state(untrack(() => read(start))), err = $state(''), busy = $state(false), file = $state()
  const std = $derived(standard(d.accent)), all = $derived({ ...std[theme], ...d.own[theme] })
  // What gets saved: only what differs from the built-in theme. An accent of your own isn't built in.
  const colors = $derived(Object.fromEntries(MODES.map(m => [m, { ...(ACCENTS[d.accent] ? {} : Object.fromEntries(ACCENT_ROLES.map(k => [k, std[m][k]]))), ...d.own[m] }])))
  const flat = o => JSON.stringify(MODES.map(m => Object.entries(o[m]).sort()))
  const newPic = $derived(d.logo === 'own' && d.pic !== picture(saved.logo)), newLogo = $derived(d.logo !== 'own' && d.logo !== saved.logo)
  const dirty = $derived(newPic || newLogo || d.accent !== saved.accent || d.hues !== saved.hues || flat(colors) !== flat(saved.colors))
  const hard = $derived(unreadable(all)), touched = $derived(MODES.some(m => Object.keys(d.own[m]).length))
  // The page itself is the preview. (Saving the site's name paints the saved look, so then it is painted again.)
  $effect(() => { again; paint({ accent: d.accent, colors, hues: d.hues }) })
  $effect(() => showLogo(d.logo === 'own' ? d.pic : d.logo))
  onDestroy(() => { paint(saved); showLogo(null) })
  function accent(a) { d.accent = a; for (const m of MODES) for (const k of ACCENT_ROLES) delete d.own[m][k] }
  function set(k, v) { if (v === std[theme][k]) delete d.own[theme][k]; else d.own[theme][k] = v }
  function typed(e, k) { const v = hexOf(e.target.value); if (v) set(k, v); e.target.value = all[k] }
  async function choose(e) { const f = e.target.files[0]; e.target.value = ''; if (!f) return; err = ''; try { d.pic = await squarePng(f); d.logo = 'own' } catch (x) { err = x.message } }
  function own() { if (d.pic) d.logo = 'own'; else file.click() }
  async function save(e) {
    e.preventDefault(); busy = true; err = ''
    try {
      if (newPic) await api('/settings/logo', { method: 'POST', headers: { 'Content-Type': 'image/png' }, body: Uint8Array.from(atob(d.pic.split(',')[1]), c => c.charCodeAt(0)) })
      const r = await api('/settings', { method: 'PATCH', json: { accent: d.accent, hues: d.hues, colors: $state.snapshot(colors), ...(newLogo ? { logo: d.logo } : {}) } })
      saved = r; d = read(r); await changed(); say('Look saved')
    } catch (x) { err = x.message } finally { busy = false }
  }
</script>
<svelte:window onbeforeunload={e => { if (dirty) e.preventDefault() }} />
<form class="panel" onsubmit={save}>
  <fieldset class="three"><legend>Logo</legend>
    <button type="button" class="tile" class:on={d.logo === 'default'} aria-pressed={d.logo === 'default'} onclick={() => d.logo = 'default'}><i class="std"><Icon d={mdiRadioactive} /></i>Standard</button>
    <button type="button" class="tile" class:on={d.logo === 'own'} aria-pressed={d.logo === 'own'} onclick={own}><i>{#if d.pic}<img src={d.pic} alt="" />{:else}<Icon d={mdiImagePlusOutline} />{/if}</i>Your picture</button>
    <button type="button" class="tile" class:on={d.logo === 'none'} aria-pressed={d.logo === 'none'} onclick={() => d.logo = 'none'}><i><Icon d={mdiImageOffOutline} /></i>None</button>
  </fieldset>
  <input class="vh" type="file" accept="image/*" bind:this={file} onchange={choose} tabindex="-1" aria-label="Choose a logo picture" />
  <div class="under"><p class="note">Shown next to the site's name and on the browser tab.</p>{#if d.pic}<button type="button" class="btn text" onclick={() => file.click()}>Choose another picture</button>{/if}</div>
  <fieldset class="five"><legend>Accent</legend>
    {#each Object.entries(NAMES) as [k, label] (k)}<button type="button" class="tile" class:on={d.accent === k} aria-pressed={d.accent === k} onclick={() => accent(k)}><i style="background:linear-gradient(135deg,{ACCENTS[k].dark['grad-a']},{ACCENTS[k].dark['grad-b']});color:{ACCENTS[k].dark['on-grad']}">{#if d.accent === k}<Icon d={mdiCheck} />{/if}</i>{label}</button>{/each}
    <label class="tile" class:on={!ACCENTS[d.accent]}><i class:any={!!ACCENTS[d.accent]} style={ACCENTS[d.accent] ? '' : `background:${d.accent};color:${std.dark['on-grad']}`}><Icon d={mdiEyedropper} /></i>Your own<input type="color" value={ACCENTS[d.accent]?.dark.primary ?? d.accent} oninput={e => accent(e.target.value)} aria-label="Your own accent colour" /></label>
  </fieldset>
  <label class="sw"><span class="grow"><b>Colourful games and tags</b><small>{d.hues ? 'Games take a colour from their banner, tags from their name' : 'Games and tags use the colours of the site'}</small></span><input type="checkbox" role="switch" bind:checked={d.hues} /></label>
  <details>
    <summary>Every colour</summary>
    <div class="modes" role="group" aria-label="Theme to change">
      {#each MODES as m (m)}<button type="button" class="chip" class:on={theme === m} aria-pressed={theme === m} onclick={() => { if (theme !== m) flip() }}><Icon d={m === 'dark' ? mdiWeatherNight : mdiWeatherSunny} />{m === 'dark' ? 'Dark theme' : 'Light theme'}</button>{/each}
    </div>
    <p class="note">The page shows each change right away. Visitors see it after you save.</p>
    {#each GROUPS as [title, roles] (title)}
      <h3>{title}</h3>
      <ul>{#each Object.entries(roles) as [k, label] (k)}
        <li><label class="pick"><input type="color" value={all[k]} oninput={e => set(k, e.target.value)} /><span>{label}</span></label>
          <input class="hex" value={all[k]} onchange={e => typed(e, k)} maxlength="7" spellcheck="false" autocapitalize="none" autocomplete="off" aria-label="{label}, as a colour code" />
          <button type="button" class="icon" class:gone={!d.own[theme][k]} onclick={() => delete d.own[theme][k]} aria-label="Standard colour for: {label}" title="Back to the standard colour"><Icon d={mdiRestore} /></button></li>
      {/each}</ul>
    {/each}
  </details>
  {#if hard.length}<p class="warn" role="status">Hard to read in the {theme} theme: {hard.slice(0, 3).map(([a, b]) => `“${LABELS[a]}” on “${LABELS[b]}”`).join(', ')}{hard.length > 3 ? ` and ${hard.length - 3} more` : ''}.</p>{/if}
  {#if err}<p class="err" role="alert">{err}</p>{/if}
  <div class="row end">{#if touched}<button type="button" class="btn text" onclick={() => d.own = { dark: {}, light: {} }}>Reset every colour</button>{/if}{#if dirty}<button type="button" class="btn text" onclick={() => { d = read(saved); err = '' }}>Undo changes</button>{/if}<button class="btn filled" disabled={busy || !dirty}>Save look</button></div>
</form>
<style>
  form{display:grid;gap:18px}.note{color:var(--on-surface-variant);line-height:21px}
  fieldset{border:0;margin:0;padding:0;display:grid;gap:10px;min-width:0}.three{grid-template-columns:repeat(3,1fr)}.five{grid-template-columns:repeat(5,1fr)}
  legend{padding:0 0 8px;color:var(--on-surface-variant);font-size:13px;line-height:18px;font-weight:500}
  .tile{position:relative;display:grid;justify-items:center;align-content:start;gap:8px;padding:14px 8px 10px;border-radius:16px;border:2px solid var(--outline-variant);background:var(--surface-container-high);font-weight:600;font-size:13px;line-height:20px;cursor:pointer;text-align:center}.tile.on{border-color:var(--primary)}
  .tile i{display:grid;place-items:center;width:40px;height:40px;border-radius:50%;color:var(--on-surface-variant);overflow:hidden}.tile i :global(svg){width:22px;height:22px}.tile img{width:40px;height:40px;object-fit:contain}
  .tile .std{background:var(--grad);color:var(--on-grad)}.tile .any{background:conic-gradient(#ff6b6b,#ffd43b,#51cf66,#22b8cf,#5c7cfa,#cc5de8,#ff6b6b);color:#1d1b20}
  .tile input{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer}.tile:has(:focus-visible){outline:3px solid var(--primary);outline-offset:2px}
  .under{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:-8px;min-height:44px}
  details{border-top:var(--line);border-bottom:var(--line);padding:4px 0}summary{padding:12px 4px;font-weight:600;font-size:15px;cursor:pointer;border-radius:8px}details[open]{padding-bottom:16px}
  .modes{display:flex;gap:8px;margin:8px 0 12px}h3{font-size:14px;line-height:20px;font-weight:600;margin:20px 0 4px}
  ul{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:0 24px}
  li{display:flex;align-items:center;gap:4px;min-width:0;min-height:48px}
  .pick{flex:1;min-width:0;display:flex;align-items:center;gap:12px;cursor:pointer;line-height:18px}
  .pick input{appearance:none;width:32px;height:32px;padding:0;border:1px solid var(--outline);border-radius:50%;overflow:hidden;background:none;cursor:pointer;flex:none}
  .pick input::-webkit-color-swatch-wrapper{padding:0}.pick input::-webkit-color-swatch{border:0}.pick input::-moz-color-swatch{border:0}
  .hex{width:80px;height:36px;padding:0 8px;border-radius:10px;border:1px solid var(--outline-variant);background:var(--surface-container-low);font:500 13px ui-monospace,monospace;flex:none}
  li .icon{width:36px;height:36px}li .icon :global(svg){width:18px;height:18px}.gone{visibility:hidden}
  .warn{background:var(--tertiary-container);color:var(--on-tertiary-container);border-radius:16px;padding:12px 16px;line-height:21px}.end{flex-wrap:wrap}
  @media(max-width:719px){ul{grid-template-columns:1fr}}
  @media(max-width:639px){.five{grid-template-columns:repeat(3,1fr)}.row .filled{flex:1}}
</style>
