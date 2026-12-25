<script>
  import { mdiMagnify, mdiClose, mdiLockOutline, mdiEarth, mdiMovieOpenOutline, mdiCalendarRange, mdiAlertCircleOutline, mdiCheckboxMultipleMarkedOutline, mdiShareVariant, mdiShareVariantOutline, mdiPencilOutline, mdiDeleteOutline, mdiImagePlusOutline, mdiImageRemoveOutline } from '@mdi/js'
  import { untrack } from 'svelte'
  import Icon from './Icon.svelte'
  import AlbumDialog from './AlbumDialog.svelte'
  import Card from './Card.svelte'
  import { api, hue, mins, clips, groups, hueOf, period } from './lib.js'
  let { admin, site, tagline, search, cats, share, refresh, go, say } = $props()
  const p0 = new URLSearchParams(untrack(() => search))
  let q = $state(p0.get('q') || ''), game = $state(p0.get('game') || ''), tags = $state(p0.get('tag')?.split(',') || []), sort = $state(p0.get('sort') || 'newest')
  const show = p0.get('show') || '', album = p0.get('album') || ''
  const banner = $derived(album ? cats?.albums.find(a => a.key === album) : game ? cats?.games.find(g => g.name === game) : tags.length === 1 ? cats?.tags.find(t => t.name === tags[0]) : null)
  const lost = $derived(album && cats && !banner)
  let from = $state(p0.get('from') || ''), to = $state(p0.get('to') || ''), dates = $state(!!(p0.get('from') || p0.get('to')))
  let data = $state(null), err = $state(''), more = $state(false), run = 0, timer, end = $state()
  const day = (s, add = 0) => { const [y, m, d] = s.split('-').map(Number); return Math.floor(new Date(y, m - 1, d + add) / 1000) }
  const params = $derived.by(() => { const p = new URLSearchParams(); if (show) p.set('show', show); if (album) p.set('album', album); if (q.trim()) p.set('q', q.trim()); if (game) p.set('game', game); if (tags.length) p.set('tag', tags.join(',')); if (sort !== 'newest') p.set('sort', sort); if (from) p.set('from', from); if (to) p.set('to', to); return p.toString() })
  async function load(offset = 0) {
    const n = ++run, p = new URLSearchParams(params); p.delete('from'); p.delete('to')
    if (from) p.set('date_from', day(from)); if (to) p.set('date_to', day(to, 1)); p.set('offset', offset)
    try { const d = await api('/clips?' + p); if (n !== run) return; data = offset ? { ...d, clips: [...data.clips, ...d.clips] } : d; err = '' }
    catch (e) { if (n === run) err = e.message }
    finally { more = false }
  }
  $effect(() => { const s = params; clearTimeout(timer); timer = setTimeout(() => { go('/' + (s ? '?' + s : ''), true); load() }, untrack(() => data) ? 180 : 0); return () => clearTimeout(timer) })
  // Refresh while something is still processing
  $effect(() => { if (data?.clips.some(c => c.status === 'queued' || c.status === 'processing') && data.clips.length <= 60) { const t = setTimeout(() => load(), 5000); return () => clearTimeout(t) } })
  $effect(() => { if (!end) return; const o = new IntersectionObserver(e => { if (e[0].isIntersecting && data && data.clips.length < data.total && !more) { more = true; load(data.clips.length) } }, { rootMargin: '600px' }); o.observe(end); return () => o.disconnect() })
  const toggle = t => tags = tags.includes(t) ? tags.filter(x => x !== t) : [...tags, t]
  const filtered = $derived(!!(q || game || tags.length || from || to))
  const rows = $derived(data ? groups(data.clips.map((c, i) => ({ c, i })), ({ c }) => sort === 'newest' || sort === 'oldest' ? period(c.recorded_at) : sort === 'game' ? c.game : '') : [])
  // "/" jumps to the search field, like on most video sites
  let box = $state()
  function key(e) { if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.target.closest('input,select,textarea,dialog')) { e.preventDefault(); box.focus() } else if (e.key === 'Escape' && picking && !e.target.closest('dialog')) stop() }
  // Picking several clips at once
  let picking = $state(false), picked = $state([]), last = -1, filing = $state(false), working = $state(false)
  const stop = () => { picking = false; picked = []; last = -1 }
  function tap(e, i) {
    if (!picking) return; e.preventDefault()
    const c = data.clips[i].code, on = !picked.includes(c)
    const span = e.shiftKey && last >= 0 ? data.clips.slice(Math.min(i, last), Math.max(i, last) + 1).map(x => x.code) : [c]
    picked = on ? [...new Set([...picked, ...span])] : picked.filter(x => !span.includes(x)); last = i
  }
  async function all() {
    try { const p = new URLSearchParams(params), out = []; p.delete('from'); p.delete('to'); if (from) p.set('date_from', day(from)); if (to) p.set('date_to', day(to, 1)); p.set('limit', 200)
      for (let d; !d || out.length < d.total && d.clips.length;) { p.set('offset', out.length); d = await api('/clips?' + p); out.push(...d.clips.map(c => c.code)) } picked = out } catch (e) { say(e.message) }
  }
  async function many(body, msg) { working = true; try { await api('/clips/bulk', { json: { codes: picked, ...body } }); say(msg(clips(picked.length))); stop(); load(); refresh() } catch (e) { say(e.message) } finally { working = false } }
  async function flip(c) { try { await api('/clips/' + c.code, { method: 'PATCH', json: { public: !c.public } }); c.public = !c.public; say(c.public ? 'Now public' : 'Now private'); refresh() } catch (e) { say(e.message) } }
  let ren = $state(), del = $state(), newName = $state('')
  async function rename(e) { e.preventDefault(); try { await api('/albums/' + album, { method: 'PATCH', json: { name: newName } }); ren.close(); refresh() } catch (x) { say(x.message) } }
  async function removeAlbum() { try { await api('/albums/' + album, { method: 'DELETE' }); del.close(); say('Album deleted. Its clips are still in your library.'); go('/albums') } catch (x) { say(x.message) } }
  const clear = () => { q = ''; game = ''; tags = []; from = ''; to = '' }
</script>
<svelte:window onkeydown={key} />
<main>
  {#if banner}
    <div class="hero hue" class:plain={!banner.hero} style="--h:{hueOf(banner)}">
      {#if banner.hero || banner.thumb}<img class="bg" src={banner.hero || banner.thumb} alt="" />{/if}
      <div class="ht">{#if banner.logo}<h1 class="vh">{banner.name}</h1><img class="logo" class:white={banner.logo_dark} src={banner.logo} alt="" />{:else}<h1>{banner.kind === 'tag' ? '#' : ''}{banner.name}</h1>{/if}<p>{clips(banner.count)}, {mins(banner.duration)}</p></div>
      {#if admin}<div class="ha"><button class="btn" class:on={banner.share} onclick={() => share(banner)}><Icon d={banner.share ? mdiShareVariant : mdiShareVariantOutline} />{banner.share ? 'Shared' : 'Share'}</button>
        {#if album}<button class="btn sq" onclick={() => { newName = banner.name; ren.showModal() }} aria-label="Rename album" title="Rename"><Icon d={mdiPencilOutline} /></button><button class="btn sq" onclick={() => del.showModal()} aria-label="Delete album" title="Delete album"><Icon d={mdiDeleteOutline} /></button>{/if}</div>{/if}
    </div>
  {:else if !game && !album}<div class="intro" class:home={!show}><h1>{show === 'public' ? 'Public clips' : show === 'private' ? 'Private clips' : site}</h1>{#if tagline && !show}<p>{tagline}</p>{/if}</div>{/if}
  <div class="find">
    <label class="search"><Icon d={mdiMagnify} /><input bind:this={box} type="search" bind:value={q} placeholder="Search clips" aria-label="Search titles, games and tags" title="Shortcut: /" /></label>
    <select bind:value={sort} aria-label="Sort clips">
      <option value="newest">Newest</option><option value="oldest">Oldest</option><option value="views">Most viewed</option><option value="game">By game</option><option value="longest">Longest</option><option value="shortest">Shortest</option>
    </select>
    <button class="icon float" class:on={dates} onclick={() => { dates = !dates; if (!dates) from = to = '' }} aria-label="Filter by date" aria-pressed={dates} title="Filter by date"><Icon d={mdiCalendarRange} /></button>
    {#if admin}<button class="icon float" class:on={picking} onclick={() => picking ? stop() : picking = true} aria-label="Select clips" aria-pressed={picking} title="Select clips"><Icon d={mdiCheckboxMultipleMarkedOutline} /></button>{/if}
  </div>
  {#if dates}<div class="chips"><label class="date">From <input type="date" bind:value={from} max={to || undefined} /></label><label class="date">To <input type="date" bind:value={to} min={from || undefined} /></label></div>{/if}
  {#if data && (data.games.length > 1 || data.tags.length || filtered)}
    <div class="chips" role="group" aria-label="Filter by game and tag">
      {#if filtered}<button class="chip" onclick={clear}><Icon d={mdiClose} />Clear</button>{/if}
      {#if !album || data.games.length > 1}{#each data.games as g (g.name)}<button class="chip hue" style="--h:{cats?.games.find(x => x.name === g.name)?.hue ?? 285}" class:on={game === g.name} aria-pressed={game === g.name} onclick={() => game = game === g.name ? '' : g.name}><i></i>{g.name}<small>{g.count}</small></button>{/each}{/if}
      {#each data.tags as t (t.name)}<button class="chip tag hue" style="--h:{hue(t.name)}" class:on={tags.includes(t.name)} aria-pressed={tags.includes(t.name)} onclick={() => toggle(t.name)}>#{t.name}<small>{t.count}</small></button>{/each}
    </div>
  {/if}
  {#if lost}<div class="empty"><Icon d={mdiAlertCircleOutline} /><h2>{admin ? "This album doesn't exist" : "This album isn't shared with you"}</h2><p>{admin ? 'It may have been deleted. Its clips are still in your library.' : 'Ask the owner for its share link.'}</p><a class="btn tonal" href="/" data-link>See all clips</a></div>
  {:else if err}<div class="empty"><Icon d={mdiAlertCircleOutline} /><h2>The clips couldn't be loaded</h2><p>{err}</p><button class="btn tonal" onclick={() => load()}>Try again</button></div>
  {:else if data && !data.clips.length}
    <div class="empty"><Icon d={mdiMovieOpenOutline} />
      {#if filtered}<h2>No clips match</h2><p>Try fewer words, or clear the filters to see everything.</p><button class="btn tonal" onclick={clear}>Clear filters</button>
      {:else if album}<h2>This album is empty</h2>{#if admin}<p>Select clips in your library and add them here.</p><a class="btn tonal" href="/" data-link>Go to all clips</a>{:else}<p>Clips show up here as soon as the owner adds them.</p>{/if}
      {:else if show}<h2>{show === 'public' ? 'Nothing is public yet' : 'Nothing is private'}</h2><p>{show === 'public' ? 'Click the lock on a clip to let everyone find it.' : 'Everyone can find all of your clips.'}</p>
      {:else if admin}<h2>Add your first clip</h2><p>Drop a video anywhere on this page, or export one in FTHR once your PC has an upload token.</p><a class="btn filled" href="/upload" data-link>Upload clips</a>
      {:else}<h2>Nothing to watch yet</h2><p>Public clips will show up here.</p>{/if}</div>
  {:else if data}
    {#each rows as g (g.name)}
      <section>
        {#if g.name}<h2>{g.name}</h2>{/if}
        <div class="grid">
          {#each g.clips as { c, i } (c.code)}<Card clip={c} {admin} {picking} picked={picked.includes(c.code)} tap={e => tap(e, i)} flip={() => flip(c)} {say} />{/each}
        </div>
      </section>
    {/each}
  {:else}
    <div class="grid wait" role="status" aria-label="Loading clips">{#each [1, 2, 3, 4, 5, 6, 7, 8] as i (i)}<div><i></i><b></b><b></b></div>{/each}</div>
  {/if}
  <div bind:this={end}></div>
</main>
{#if picking}
  <div class="tools" role="toolbar" aria-label="Selected clips">
    <button class="icon" onclick={stop} aria-label="Stop selecting"><Icon d={mdiClose} /></button><b aria-live="polite">{picked.length} selected</b>
    <button class="btn text" onclick={all}>Select all{data ? ` ${data.total}` : ''}</button>
    <button class="btn tonal" disabled={!picked.length || working} onclick={() => many({ public: true }, n => `${n} now public`)}><Icon d={mdiEarth} />Make public</button>
    <button class="btn tonal" disabled={!picked.length || working} onclick={() => many({ public: false }, n => `${n} now private`)}><Icon d={mdiLockOutline} />Make private</button>
    <button class="btn tonal" disabled={!picked.length || working} onclick={() => filing = true}><Icon d={mdiImagePlusOutline} />Add to album</button>
    {#if album}<button class="btn tonal" disabled={!picked.length || working} onclick={() => many({ remove_album: album }, n => `Removed ${n} from the album`)}><Icon d={mdiImageRemoveOutline} />Remove from album</button>{/if}
  </div>
{/if}
{#if filing}<AlbumDialog codes={picked} albums={cats?.albums ?? []} close={() => filing = false} changed={() => { stop(); refresh() }} {say} />{/if}
<dialog bind:this={ren}><h2>Rename album</h2><form onsubmit={rename}><label class="field">Name<input bind:value={newName} maxlength="80" required /></label><div class="row"><button type="button" class="btn text" onclick={() => ren.close()}>Cancel</button><button class="btn filled">Save</button></div></form></dialog>
<dialog bind:this={del}><h2>Delete this album?</h2><p>Its clips stay in your library. {banner?.share ? 'The share link stops working.' : ''}</p><div class="row" style="margin-top:20px"><button class="btn text" onclick={() => del.close()}>Cancel</button><button class="btn text danger" onclick={removeAlbum}>Delete album</button></div></dialog>
<style>
  main{max-width:1760px;margin:auto;padding:24px 28px 72px}
  .intro{margin-bottom:20px}.intro h1{font-size:34px;line-height:40px;font-weight:750;letter-spacing:-.01em;overflow-wrap:anywhere}.intro p{margin-top:4px;font-size:16px;line-height:24px;color:var(--on-surface-variant);max-width:70ch}
  .hero{position:relative;display:flex;align-items:flex-end;height:clamp(180px,22vw,300px);border-radius:28px;overflow:hidden;background:var(--hd);color:var(--on-label);margin-bottom:20px}
  .hero .bg{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
  .hero.plain .bg{filter:blur(18px) saturate(1.3);scale:1.15;opacity:.45}
  .hero::after{content:"";position:absolute;inset:0;background:linear-gradient(to top,color-mix(in oklab,var(--hd) 92%,transparent),transparent 75%)}
  .ht{position:relative;z-index:1;padding:24px 28px;display:grid;gap:12px;justify-items:start}
  .ht .logo{width:auto;height:auto;max-width:min(360px,60vw);max-height:110px;object-fit:contain;filter:drop-shadow(0 2px 8px rgb(0 0 0/.55))}
  .ht .white{filter:brightness(0) invert(1) drop-shadow(0 2px 8px rgb(0 0 0/.55))}
  .ht h1:not(.vh){font-size:40px;line-height:44px;font-weight:750}.ht p{font-size:16px;font-weight:500}
  .ha{position:absolute;z-index:2;right:20px;top:20px;display:flex;gap:8px}.ha .btn{background:color-mix(in srgb,var(--label) 80%,transparent);color:var(--on-label)}.ha .btn.on{background:var(--primary);color:var(--on-primary)}.ha .sq{width:44px;padding:0}.ha .sq :global(svg){margin:0}
  .find{display:flex;gap:8px;align-items:center;margin-bottom:14px}
  .search{flex:1;display:flex;align-items:center;gap:14px;height:56px;padding:0 22px;border-radius:28px;background:var(--surface-container-high);border:var(--line);min-width:0}
  .search:focus-within{outline:2px solid var(--primary);outline-offset:-1px}
  .search input{flex:1;min-width:0;border:0;background:none;outline:0;font-size:17px;font-weight:500}
  .search input::placeholder{color:var(--on-surface-variant)}
  select{height:48px;border-radius:24px;padding:0 16px;border:var(--line);background:var(--surface-container-high);font-weight:600}
  select option{background:var(--surface-container-high)}
  .date{display:flex;align-items:center;gap:8px;color:var(--on-surface-variant)}
  .date input{height:44px;border-radius:14px;border:1px solid var(--outline);background:none;padding:0 12px;color:var(--on-surface)}
  .chips{display:flex;gap:8px;overflow-x:auto;padding:4px;margin:0 -4px 6px;scrollbar-width:none;mask-image:linear-gradient(90deg,#000 calc(100% - 32px),transparent);padding-right:32px}
  .chip i{width:10px;height:10px;border-radius:50%;background:var(--ha)}.chip.tag{color:var(--ha)}
  .chip.hue.on{background:var(--hc);color:var(--ho)}
  section h2{font-size:18px;line-height:24px;font-weight:650;margin:26px 0 14px}
  .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,272px),1fr));gap:28px 20px}
  section:first-of-type .grid:first-child,.wait{margin-top:18px}
  .wait i,.wait b{display:block;background:var(--surface-container);animation:pulse 1.4s ease-in-out .15s infinite alternate}.wait i{aspect-ratio:16/9;border-radius:16px}.wait b{height:14px;border-radius:7px;margin-top:14px;width:78%}.wait b+b{width:46%;margin-top:10px}
  @keyframes pulse{to{background:var(--surface-container-highest)}}
  .tools{position:sticky;bottom:calc(16px + var(--navh));z-index:10;width:fit-content;max-width:calc(100% - 24px);margin:0 auto 16px;display:flex;align-items:center;gap:8px;padding:10px 14px 10px 8px;border-radius:32px;background:var(--surface-container-highest);border:var(--line);box-shadow:var(--lift);overflow-x:auto;scrollbar-width:none}.tools b{font-weight:600;white-space:nowrap;padding-right:8px;font-variant-numeric:tabular-nums}.tools>*{flex:none}
  @media(max-width:639px){main{padding:8px 16px 32px}.intro{margin-bottom:14px}.home h1{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}.intro h1{font-size:26px;line-height:32px}.ht{padding:16px 20px}.ht .logo{max-height:64px}.ht h1:not(.vh){font-size:28px;line-height:32px}
    .find{flex-wrap:wrap}.search{flex-basis:100%}select{flex:1;min-width:0}.grid{gap:24px}.tools{flex-wrap:wrap;border-radius:28px;padding:10px 12px}.tools .btn{padding:0 16px}}
</style>
