<script>
  import { mdiPlus, mdiCheck, mdiImageMultipleOutline } from '@mdi/js'
  import { untrack } from 'svelte'
  import Icon from './Icon.svelte'
  import { api, clips } from './lib.js'
  // codes: clips to file away; inside: albums a single clip is already in (null when several are picked)
  let { codes, inside = null, albums, close, changed, say } = $props()
  let dlg = $state(), name = $state(''), busy = $state(false), mine = $state(untrack(() => [...(inside ?? [])]))
  $effect(() => dlg.showModal())
  async function put(a) {
    busy = true; const n = codes.length
    try {
      const out = mine.includes(a.key)
      await api('/clips/bulk', { json: { codes, [out ? 'remove_album' : 'add_album']: a.key } })
      mine = out ? mine.filter(x => x !== a.key) : [...mine, a.key]; changed(mine)
      say(out ? `Removed from ${a.name}` : `Added ${n === 1 ? '' : clips(n) + ' '}to ${a.name}`); if (!inside) dlg.close()
    } catch (e) { say(e.message) } finally { busy = false }
  }
  async function make(e) { e.preventDefault(); try { const a = await api('/albums', { json: { name } }); name = ''; await put({ key: a.code, name: a.name }) } catch (x) { say(x.message) } }
</script>
<dialog bind:this={dlg} onclose={close}>
  <h2>{inside ? 'Albums' : `Add ${clips(codes.length)} to an album`}</h2>
  <div class="list">{#each albums as a (a.key)}<button class="item" class:on={mine.includes(a.key)} aria-pressed={mine.includes(a.key)} disabled={busy} onclick={() => put(a)}><Icon d={mine.includes(a.key) ? mdiCheck : mdiImageMultipleOutline} /><b>{a.name}</b><small>{a.count}</small></button>{/each}</div>
  <form onsubmit={make}><label class="field">New album<input bind:value={name} maxlength="80" required placeholder="Name" /></label><div class="row"><button type="button" class="btn text" onclick={() => dlg.close()}>{inside ? 'Done' : 'Cancel'}</button><button class="btn filled" disabled={busy || !name.trim()}><Icon d={mdiPlus} />Create and add</button></div></form>
</dialog>
<style>
  .list{display:grid;gap:4px;max-height:40vh;overflow:auto;margin-bottom:20px}.list:empty{display:none}
  .item{display:flex;align-items:center;gap:12px;height:48px;padding:0 16px;border-radius:24px;text-align:left;width:100%}.item b{flex:1;font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.item.on{background:var(--primary-container);color:var(--on-primary-container)}
</style>
