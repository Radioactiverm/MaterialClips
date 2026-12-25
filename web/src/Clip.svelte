<script>
  import { mdiLinkVariant, mdiShareVariantOutline, mdiDownload, mdiPencilOutline, mdiDeleteOutline, mdiArrowLeft, mdiEarth, mdiLockOutline,
    mdiRefresh, mdiImageMultipleOutline, mdiClockOutline, mdiProgressClock, mdiAlertCircleOutline } from '@mdi/js'
  import { onDestroy } from 'svelte'
  import Icon from './Icon.svelte'
  import AlbumDialog from './AlbumDialog.svelte'
  import Editor from './Editor.svelte'
  import Player from './Player.svelte'
  import Card from './Card.svelte'
  import { api, dur, when, size, hue, views, copyText } from './lib.js'
  // inside: opened from another page here, so playing at once is what the visitor asked for
  let { code, admin, albums, games, inside, refresh, go, say } = $props()
  let filing = $state(false), editing = $state(false)
  let clip = $state(null), err = $state(''), more = $state([]), dead = false
  let t = $state(0), poll, seen = false, del = $state()
  const jump = Math.max(0, +new URLSearchParams(location.search).get('t') || 0)
  const busy = $derived(clip?.status === 'ready' && clip.share_status === 'pending')

  async function load() {
    clearTimeout(poll)
    try {
      const c = await api('/clips/' + code); if (dead) return
      const done = busy && c.share_status === 'ready'
      clip = c; document.title = c.title
      if (c.status === 'ready' && !seen) { seen = true; around(c); api(`/clips/${code}/view`, { method: 'POST' }).catch(() => {}) }
      if (done) { t = 0; say('Your edit is ready'); refresh() }
      if (!['ready', 'error'].includes(c.status) || c.share_status === 'pending') poll = setTimeout(load, c.status === 'ready' ? 1000 : 2500)
    } catch (e) { if (clip) poll = setTimeout(load, 5000); else err = e.message }
  }
  load()
  onDestroy(() => { dead = true; clearTimeout(poll) })
  // More clips of the same game, then the newest of the rest
  async function around(c) {
    const get = q => api('/clips?limit=13&' + q).then(d => d.clips.filter(x => x.code !== code && x.status === 'ready')).catch(() => [])
    const same = await get('game=' + encodeURIComponent(c.game)), rest = same.length < 8 ? await get('sort=newest') : []
    more = [...same, ...rest.filter(x => !same.some(y => y.code === x.code))].slice(0, 12)
  }
  const next = () => { if (more.length) go('/c/' + more[0].code) }
  const redo = async () => { try { await api(`/clips/${code}/mix`, { json: {} }); load() } catch (e) { say(e.message) } }
  function edit() { if (!clip.full_duration) return say('The full recording is still being prepared. Try again in a minute.'); editing = true; scrollTo(0, 0) }
  function saved(media) { editing = false; t = 0; say(media ? 'Saved. The new version is being made.' : 'Changes saved'); refresh(); load() }
  async function patch(body, msg) { try { const c = await api('/clips/' + code, { method: 'PATCH', json: body }); clip = c; say(msg); refresh(); return true } catch (e) { say(e.message) } }
  const send = () => navigator.share({ title: clip.title, url: clip.url }).catch(() => {})
  const phone = !!navigator.share && matchMedia('(pointer:coarse)').matches
  const copy = async (at = 0) => { const u = clip.url + (at ? `?t=${at}` : ''); say(await copyText(u) ? at ? `Link to ${dur(at)} copied` : 'Link copied' : u) }
  async function remove() { try { await api('/clips/' + code, { method: 'DELETE' }); del.close(); say('Clip deleted'); go('/') } catch (e) { say(e.message) } }
</script>
{#if filing}<AlbumDialog codes={[code]} inside={clip.albums ?? []} {albums} close={() => filing = false} changed={m => { clip.albums = m; refresh() }} {say} />{/if}
<main class:ed={editing}>
  <a class="icon float back" href="/" data-link aria-label="Back to all clips" title="All clips"><Icon d={mdiArrowLeft} /></a>
  {#if err}<div class="empty"><Icon d={mdiAlertCircleOutline} /><h2>{err}</h2><p>The link may be mistyped, or the clip was deleted.</p><a class="btn tonal" href="/" data-link>See all clips</a></div>
  {:else if clip && editing}<Editor {clip} {games} close={() => editing = false} {saved} {say} />
  {:else if clip}
    <section class="left">
      {#if clip.status === 'ready'}<Player {clip} bind:t start={jump} autoplay={inside} copy={() => copy()} {next} />
      {:else}<div class="wait">
        {#if clip.status === 'error'}<Icon d={mdiAlertCircleOutline} /><h2>This clip couldn't be processed</h2>{#if clip.error}<p>{clip.error}</p>{/if}{#if admin}<button class="btn tonal" onclick={async () => { try { await api(`/clips/${code}/retry`, { method: 'POST' }); load() } catch (e) { say(e.message) } }}><Icon d={mdiRefresh} />Try again</button>{/if}
        {:else}<Icon d={mdiProgressClock} /><h2>Getting this clip ready</h2><p>It starts here by itself, usually within a minute.</p>{/if}</div>{/if}
      {#if admin && busy}<p class="work" role="status"><Icon d={mdiProgressClock} />Making the new version. Until it's ready, everyone still sees the old one.</p>
      {:else if admin && clip.share_status === 'error'}<p class="work bad" role="alert"><Icon d={mdiAlertCircleOutline} />The new version couldn't be made, so the old one is still shown.<button class="btn text" onclick={redo}>Try again</button></p>{/if}
      <div class="about">
        <h1>{clip.title}</h1>
        <div class="info"><a class="badge hue" style="--h:{clip.hue}" href="/?game={encodeURIComponent(clip.game)}" data-link>{clip.game}</a>{#if admin}<span class="pv" class:pub={clip.public} title={clip.public ? 'Everyone can find this clip on the site' : 'Only you, people you shared its category with, and anyone with its direct link'}><Icon d={clip.public ? mdiEarth : mdiLockOutline} />{clip.public ? 'Public' : 'Private'}</span>{/if}<span>{when(clip.recorded_at)}</span>{#if clip.width}<span>{clip.height}p{Math.round(clip.fps) || ''}</span>{/if}{#if admin}<span>{size(clip.size)}</span>{/if}<span>{views(clip.views)}</span>{#each clip.tags as x (x)}<a class="tg hue" style="--h:{hue(x)}" href="/?tag={encodeURIComponent(x)}" data-link>#{x}</a>{/each}</div>
        <div class="acts">
          {#if phone}<button class="btn filled" onclick={send}><Icon d={mdiShareVariantOutline} />Share</button><button class="btn tonal" onclick={() => copy()}><Icon d={mdiLinkVariant} />Copy link</button>
          {:else}<button class="btn filled" onclick={() => copy()} title="Shortcut: C"><Icon d={mdiLinkVariant} />Copy link</button>{/if}
          {#if t >= 1}<button class="btn tonal" onclick={() => copy(Math.floor(t))}><Icon d={mdiClockOutline} />Copy link at {dur(Math.floor(t))}</button>{/if}
          {#if clip.status === 'ready'}<a class="btn tonal" href="{clip.share}?download=1"><Icon d={mdiDownload} />Download</a>{/if}
          {#if admin}<button class="btn tonal" onclick={edit} disabled={clip.status !== 'ready' || busy}><Icon d={mdiPencilOutline} />Edit</button>
            <button class="btn tonal" onclick={() => patch({ public: !clip.public }, clip.public ? 'Now private. Its direct link still works.' : 'Now public')}><Icon d={clip.public ? mdiLockOutline : mdiEarth} />{clip.public ? 'Make private' : 'Make public'}</button>
            <button class="btn tonal" onclick={() => filing = true}><Icon d={mdiImageMultipleOutline} />Albums{clip.albums?.length ? ` (${clip.albums.length})` : ''}</button>
            <button class="btn text danger" onclick={() => del.showModal()}><Icon d={mdiDeleteOutline} />Delete</button>{/if}
        </div>
      </div>
    </section>
    {#if more.length}<aside aria-label="More clips"><h2>More clips</h2><div class="list">{#each more as c (c.code)}<Card clip={c} wide {say} />{/each}</div></aside>{/if}
  {:else}<div class="wait sk" role="status" aria-label="Loading the clip"></div>{/if}
</main>
<dialog bind:this={del}><h2>Delete this clip?</h2><p style="margin-bottom:24px">Its link will stop working. The original file is moved to the server's “.deleted” folder.</p><div class="row"><button class="btn text" onclick={() => del.close()}>Cancel</button><button class="btn text danger" onclick={remove}>Delete</button></div></dialog>
<style>
  main{display:grid;grid-template-columns:minmax(0,1fr);gap:16px 28px;max-width:1760px;margin:auto;padding:16px 28px 72px;align-items:start}
  main.ed{max-width:1720px}
  .back{grid-column:1/-1;justify-self:start}
  .work{display:flex;align-items:center;flex-wrap:wrap;gap:10px;margin-top:16px;padding:12px 18px;border-radius:16px;background:var(--secondary-container);color:var(--on-secondary-container)}.work.bad{background:var(--error-container);color:var(--on-error-container)}
  .wait{display:grid;place-content:center;justify-items:center;gap:10px;aspect-ratio:16/9;max-height:78vh;width:100%;border-radius:20px;background:var(--surface-container);border:var(--line);color:var(--on-surface-variant);padding:24px;text-align:center}
  .wait>:global(svg){width:40px;height:40px;color:var(--primary)}.wait h2{font-size:20px;line-height:28px;font-weight:600;color:var(--on-surface)}.wait p{max-width:56ch;overflow-wrap:anywhere}
  h1{font-size:26px;line-height:33px;font-weight:700;margin:18px 0 10px;overflow-wrap:anywhere}
  .info{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px;color:var(--on-surface-variant)}
  .badge{font-size:13px;padding:3px 11px;border-radius:9px}.badge:hover{text-decoration:underline}.tg{color:var(--ha);font-weight:500}.tg:hover{text-decoration:underline}
  .pv{display:flex;align-items:center;gap:6px;font-weight:600}.pv :global(svg){width:18px;height:18px}.pv.pub{color:var(--ok)}
  .acts{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px}
  aside h2{font-size:18px;line-height:24px;font-weight:650;margin:12px 0 14px}
  .list{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,272px),1fr));gap:24px 20px}
  @media(min-width:1280px){main:not(.ed):has(aside){grid-template-columns:minmax(0,1fr) 336px}aside h2{margin-top:0}.list{grid-template-columns:minmax(0,1fr);gap:16px}}
  @media(max-width:639px){main{padding:0 0 32px}.back{margin:4px 16px 0}.about,aside,.work{margin-inline:16px}h1{font-size:21px;line-height:28px}main.ed{padding:0 16px 32px}main.ed .back{margin-left:0}.wait{border-radius:0;border-inline:0}.acts .btn{flex:1 1 auto;padding:0 18px}}
</style>
