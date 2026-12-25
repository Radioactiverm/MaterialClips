<script>
  import { mdiControllerClassicOutline, mdiPound, mdiImageMultipleOutline, mdiPlus, mdiShareVariantOutline, mdiShareVariant } from '@mdi/js'
  import Icon from './Icon.svelte'
  import { api, mins, clips, hrefOf, hueOf } from './lib.js'
  let { kind, cats, admin, share, refresh, go, say } = $props()
  const KINDS = { games: ['Games', mdiControllerClassicOutline, 'Games show up here once there are clips to see.'], tags: ['Tags', mdiPound, 'Tags show up here once clips have them.'], albums: ['Albums', mdiImageMultipleOutline, 'Put any clips together in an album, whatever the game.'] }
  let dlg = $state(), name = $state('')
  const list = $derived(cats?.[kind] ?? [])
  async function make(e) { e.preventDefault(); try { const a = await api('/albums', { json: { name } }); dlg.close(); name = ''; refresh(); go('/?album=' + a.code) } catch (x) { say(x.message) } }
</script>
<main>
  <div class="top2"><div class="tabs" role="group" aria-label="Categories">
      {#each Object.entries(KINDS) as [k, [label, d]] (k)}{#if admin || k === 'games' || cats?.[k].length || k === kind}<a class="tab" class:on={k === kind} href="/{k}" data-link aria-current={k === kind ? 'page' : undefined}><Icon {d} />{label}</a>{/if}{/each}
    </div>{#if admin && kind === 'albums'}<button class="btn filled" onclick={() => dlg.showModal()}><Icon d={mdiPlus} />New album</button>{/if}</div>
  <h1 class="vh">{KINDS[kind][0]}</h1>
  {#if cats && !list.length}<div class="empty"><Icon d={KINDS[kind][1]} /><p>{KINDS[kind][2]}</p></div>{/if}
  <div class="grid" class:sm={kind === 'tags'}>
    {#each list as g (g.key)}
      <div class="tile hue" style="--h:{hueOf(g)}">
        <a href={hrefOf(g)} data-link>
          <div class="art" class:plain={kind === 'games' && !g.hero}>
            {#if g.hero || g.thumb}<img class="bg" src={g.hero || g.thumb} alt="" loading="lazy" />{/if}
            {#if g.logo}<img class="logo" class:white={g.logo_dark} src={g.logo} alt={g.name} loading="lazy" />{:else}<span class="word">{kind === 'tags' ? '#' : ''}{g.name}</span>{/if}
          </div>
          <div class="cap"><b>{clips(g.count)}</b><span>{mins(g.duration)}</span></div>
        </a>
        {#if admin}<button class="sh" class:on={g.share} onclick={() => share(g)} aria-label={g.share ? `${g.name} is shared. Manage link` : `Share ${g.name}`} title={g.share ? 'Shared' : 'Share'}><Icon d={g.share ? mdiShareVariant : mdiShareVariantOutline} />{#if g.share}Shared{/if}</button>{/if}
      </div>
    {/each}
  </div>
</main>
<dialog bind:this={dlg}><h2>New album</h2><form onsubmit={make}><label class="field">Name<input bind:value={name} maxlength="80" required /></label><div class="row"><button type="button" class="btn text" onclick={() => dlg.close()}>Cancel</button><button class="btn filled">Create album</button></div></form></dialog>
<style>
  main{max-width:1760px;margin:auto;padding:24px 28px 72px}
  .top2{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:20px}
  .tabs{display:flex;gap:8px}.tab{display:flex;align-items:center;gap:8px;height:48px;padding:0 20px;border-radius:24px;background:var(--surface-container-high);border:var(--line);font-weight:600;font-size:15px}
  .tab:hover{background:var(--surface-container-highest)}.tab.on{background:var(--primary-container);color:var(--on-primary-container);border-color:transparent}
  .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,400px),1fr));gap:20px}.grid.sm{grid-template-columns:repeat(auto-fill,minmax(min(100%,280px),1fr))}
  .tile{position:relative;border-radius:24px;overflow:hidden;background:var(--hc);color:var(--ho);}.tile a{display:block}.tile:hover,.tile:focus-within{outline:2px solid var(--ha);outline-offset:3px}
  .art{position:relative;aspect-ratio:21/9;overflow:hidden;background:var(--hd);display:flex;align-items:flex-end;padding:20px}
  .bg{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;transition:scale .5s var(--ease)}
  .tile:hover .bg{scale:1.05}
  .plain .bg{filter:blur(14px) saturate(1.3);scale:1.15;opacity:.45}.tile:hover .plain .bg{scale:1.2}
  .art::after{content:'';position:absolute;inset:0;background:linear-gradient(to top,color-mix(in oklab,var(--hd) 85%,transparent),transparent 65%)}
  .logo{position:relative;z-index:1;max-width:62%;max-height:56%;object-fit:contain;object-position:left bottom;filter:drop-shadow(0 2px 6px rgb(0 0 0/.55))}
  .word{position:relative;z-index:1;font-size:28px;line-height:32px;font-weight:800;color:var(--on-label);overflow-wrap:anywhere;text-shadow:0 2px 8px rgb(0 0 0/.6)}
  .cap{display:flex;align-items:baseline;gap:14px;padding:14px 20px 16px}
  .cap b{flex:1;font-size:16px;line-height:24px;font-weight:600}
  .white{filter:brightness(0) invert(1) drop-shadow(0 2px 6px rgb(0 0 0/.55))}
  .cap span{white-space:nowrap;font-variant-numeric:tabular-nums}
  .sh{position:absolute;top:12px;right:12px;z-index:2;display:flex;align-items:center;gap:8px;height:40px;padding:0 10px;border-radius:20px;background:rgb(0 0 0/.55);color:var(--on-label);font-weight:500}.sh:hover{background:rgb(0 0 0/.75)}
  .sh :global(svg){width:20px;height:20px}.sh.on{background:var(--primary);color:var(--on-primary);padding-right:16px}
  .empty{display:grid;justify-items:center;gap:16px;padding:96px 16px;color:var(--on-surface-variant);font-size:16px;text-align:center}.empty :global(svg){width:48px;height:48px}
  @media(max-width:639px){main{padding:8px 16px 48px}.word{font-size:24px;line-height:28px}.top2{margin-bottom:12px}.tabs{flex:1}.tab{flex:1;justify-content:center;padding:0 8px;font-size:14px}}
</style>
