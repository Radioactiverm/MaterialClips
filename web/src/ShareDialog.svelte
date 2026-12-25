<script>
  import { mdiLinkVariant, mdiLinkVariantOff } from '@mdi/js'
  import { untrack } from 'svelte'
  import Icon from './Icon.svelte'
  import { api, clips, copyText } from './lib.js'
  // cat: a game, tag or album from /api/categories
  let { cat, close, changed, say } = $props()
  let dlg = $state(), url = $state(untrack(() => cat.share)), busy = $state(false)
  $effect(() => dlg.showModal())
  const name = $derived(cat.kind === 'tag' ? '#' + cat.name : cat.name)
  async function run(f) { busy = true; try { await f(); changed() } catch (e) { say(e.message) } finally { busy = false } }
  const copy = async () => say(await copyText(url) ? 'Share link copied' : 'Select the link and copy it')
  const make = () => run(async () => { url = (await api('/shares', { json: { kind: cat.kind, key: cat.key } })).url; await copy() })
  const stop = () => run(async () => { await api(`/shares/${cat.kind}/${encodeURIComponent(cat.key)}`, { method: 'DELETE' }); url = null; say('Sharing stopped. The old link no longer works.') })
</script>
<dialog bind:this={dlg} onclose={close}>
  <h2>Share {name}</h2>
  <p>Anyone with the link can see {cat.count === 1 ? 'the clip' : cat.count ? `all ${clips(cat.count)}` : 'every clip'} in {name}, private ones too, and any you add later. Besides that they only see your public clips.</p>
  {#if cat.kind === 'game' && cat.name === 'Desktop'}<p class="warn">Desktop clips can show chats, email addresses and other private things on your screen. Check them before you share.</p>{/if}
  {#if url}
    <label class="field">Share link<input readonly value={url} onfocus={e => e.target.select()} /></label>
    <div class="row sp"><button class="btn text danger" onclick={stop} disabled={busy}><Icon d={mdiLinkVariantOff} />Stop sharing</button><span></span><button class="btn text" onclick={() => dlg.close()}>Close</button><button class="btn filled" onclick={copy}><Icon d={mdiLinkVariant} />Copy link</button></div>
  {:else}<div class="row"><button class="btn text" onclick={() => dlg.close()}>Cancel</button><button class="btn filled" onclick={make} disabled={busy}><Icon d={mdiLinkVariant} />Create share link</button></div>{/if}
</dialog>
<style>
  dialog{width:min(520px,calc(100vw - 32px))}p{margin-bottom:20px;color:var(--on-surface-variant);line-height:22px}
  .warn{background:var(--tertiary-container);color:var(--on-tertiary-container);border-radius:16px;padding:12px 16px}
  .row{margin-top:20px;flex-wrap:wrap}.sp span{flex:1}
</style>
