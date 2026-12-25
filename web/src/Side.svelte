<script>
  import { mdiMenu, mdiMenuOpen, mdiFilmstrip, mdiControllerClassicOutline, mdiPound, mdiImageMultipleOutline, mdiChevronDown, mdiShareVariant, mdiCloudUploadOutline, mdiEarth, mdiLockOutline, mdiHarddisk, mdiMonitor, mdiHelp, mdiAccountCircleOutline, mdiLogout, mdiCogOutline, mdiWeatherNight, mdiWeatherSunny } from '@mdi/js'
  import Icon from './Icon.svelte'
  import Logo from './Logo.svelte'
  import { size, hrefOf, hueOf } from './lib.js'
  import { stats } from './upload.svelte.js'
  let { site, logo, admin, user, path, search, cats, disk, theme, open = $bindable(), mini = $bindable(), flip, signin, signout } = $props()
  const p = $derived(new URLSearchParams(search))
  const here = $derived(path !== '/' ? path.slice(1) : p.get('album') ? 'album:' + p.get('album') : p.get('game') ? 'game:' + p.get('game') : p.get('tag') ? 'tag:' + p.get('tag') : p.get('show') || 'all')
  const nav = $derived([['all', '/', mdiFilmstrip, 'All clips', cats?.total],
    ...(admin ? [['public', '/?show=public', mdiEarth, 'Public', cats?.public], ['private', '/?show=private', mdiLockOutline, 'Private', cats ? cats.total - cats.public : '']] : [])])
  const groups = $derived([['games', mdiControllerClassicOutline, 'Games'], ['tags', mdiPound, 'Tags'], ['albums', mdiImageMultipleOutline, 'Albums']].filter(([k]) => admin || k === 'games' || cats?.[k].length))
  // Between phone and desktop the menu is a narrow rail that opens over the page
  const wide = matchMedia('(min-width:1100px)'); let desk = $state(wide.matches)
  $effect(() => { const f = () => { desk = wide.matches; open = false }; wide.addEventListener('change', f); return () => wide.removeEventListener('change', f) })
  const small = $derived(desk ? mini : !open)
  let shut = $state((localStorage.shut ?? '').split(','))
  const fold = k => { shut = shut.includes(k) ? shut.filter(x => x !== k) : [...shut, k]; try { localStorage.shut = shut } catch {} }
  const shared = $derived(new Set(cats?.opened.map(o => o.kind + ':' + o.key)))
  const pc = n => disk ? (n / disk.total * 100).toFixed(1) + '%' : '0%'
  const other = $derived(disk ? disk.total - disk.free - disk.clips : 0)
</script>
<aside class="side" class:open class:mini={small}>
  <div class="head">
    <button class="icon fold" onclick={() => desk ? mini = !mini : open = !open} aria-label={small ? 'Expand menu' : 'Collapse menu'} aria-expanded={!small}><Icon d={small ? mdiMenu : mdiMenuOpen} /></button>
    <a class="brand" class:bare={logo === 'none'} href="/" data-link title={site}>{#if logo !== 'none'}<span><Logo {logo} /></span>{/if}<b>{site}</b></a>
  </div>
  {#if admin}<a class="up" class:on={path === '/upload'} href="/upload" data-link title="Upload clips" aria-label={stats.busy ? `Uploading ${stats.left}, ${stats.pct}%` : 'Upload clips'}><Icon d={mdiCloudUploadOutline} /><b>{stats.busy ? `Uploading ${stats.left} (${stats.pct}%)` : 'Upload'}</b></a>{/if}
  <nav aria-label="Main">
    {#each nav as [id, href, d, label, n], i (id)}
      <a class="item n{i}" class:on={here === id} href={href} data-link aria-current={here === id ? 'page' : undefined} title={small ? label : undefined}><Icon {d} /><b>{label}</b><small>{n ?? ''}</small></a>
    {/each}
    <h2>Categories</h2>
    {#each groups as [k, d, label], i (k)}
      <div class="grp">
        <a class="item c{i}" class:on={here === k} href="/{k}" data-link aria-current={here === k ? 'page' : undefined} title={small ? label : undefined}><Icon {d} /><b>{label}</b><small>{cats?.[k].length ?? ''}</small></a>
        {#if cats?.[k].length}<button class="icon ch" class:shut={shut.includes(k)} onclick={() => fold(k)} aria-expanded={!shut.includes(k)} aria-label="{shut.includes(k) ? 'Show' : 'Hide'} {label.toLowerCase()}"><Icon d={mdiChevronDown} /></button>{/if}
      </div>
      {#if cats && !shut.includes(k)}
        {#each cats[k] as g (g.key)}
          <a class="item sub hue {g.kind}" class:on={here === g.kind + ':' + g.key} style="--h:{hueOf(g)}" href={hrefOf(g)} data-link aria-current={here === g.kind + ':' + g.key ? 'page' : undefined} title={small ? g.name : undefined}>
            {#if g.icon}<img src={g.icon} alt="" />{:else if g.kind === 'album' && g.thumb}<img src={g.thumb} alt="" />{:else}<i><Icon d={g.kind === 'tag' ? mdiPound : g.kind === 'album' ? mdiImageMultipleOutline : g.name === 'Desktop' ? mdiMonitor : g.name === 'Uncategorized' ? mdiHelp : mdiControllerClassicOutline} /></i>{/if}<b>{g.name}</b>
            {#if g.share || shared.has(g.kind + ':' + g.key)}<span class="s" title={admin ? 'Shared by link' : 'Shared with you'}><Icon d={mdiShareVariant} /></span>{/if}<small>{g.count}</small></a>
        {/each}
      {/if}
    {/each}
  </nav>
  <div class="foot">
    {#if admin && disk}
      <div class="disk" title="{size(disk.clips)} clips, {size(other)} other, {size(disk.free)} free">
        <div class="dh"><Icon d={mdiHarddisk} /><b>Storage</b></div>
        <p><strong>{size(disk.free)}</strong> free of {size(disk.total)}</p>
        <div class="meter" role="img" aria-label="Clips use {size(disk.clips)}, other files {size(other)}, {size(disk.free)} is free"><i class="c" style="width:{pc(disk.clips)}"></i><i class="o" style="width:{pc(other)}"></i></div>
        <div class="key"><span class="c">Clips {size(disk.clips)}</span><span class="o">Other {size(other)}</span></div>
      </div>
    {/if}
    <div class="acts">
      {#if admin}<a class="icon" class:on={path === '/settings'} href="/settings" data-link aria-label="Settings" aria-current={path === '/settings' ? 'page' : undefined} title="Settings"><Icon d={mdiCogOutline} /></a>{/if}
      <button class="icon" onclick={flip} aria-label="Switch to {theme === 'dark' ? 'light' : 'dark'} theme" title="Theme"><Icon d={theme === 'dark' ? mdiWeatherSunny : mdiWeatherNight} /></button>
      {#if admin}<button class="btn text" onclick={signout} title="Signed in as {user}. Sign out" aria-label="Sign out"><Icon d={mdiLogout} /><b>Sign out</b></button>
      {:else}<button class="btn tonal" onclick={signin} title="Sign in" aria-label="Sign in"><Icon d={mdiAccountCircleOutline} /><b>Sign in</b></button>{/if}
    </div>
  </div>
</aside>
{#if open}<button class="scrim" onclick={() => open = false} aria-label="Close menu"></button>{/if}
<style>
  .side{position:sticky;top:0;height:100dvh;width:280px;display:flex;flex-direction:column;background:var(--surface);border-right:var(--line);z-index:20;flex:none}
  .head{display:flex;align-items:center;gap:4px;padding:14px 16px 12px 12px;min-height:72px}
  .brand{display:flex;align-items:center;gap:10px;min-width:0}.brand span{color:var(--primary);flex:none}.bare{padding-left:8px}
  .brand b{font-size:17px;line-height:21px;font-weight:700;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:2;line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
  nav{flex:1;overflow-y:auto;padding:0 12px 12px;scrollbar-width:thin;scrollbar-color:var(--outline-variant) transparent}
  h2{font-size:13px;line-height:18px;font-weight:600;color:var(--on-surface-variant);padding:18px 16px 8px}
  .item{display:flex;align-items:center;gap:14px;height:46px;padding:0 16px;border-radius:23px}
  .item>:global(svg){color:var(--on-surface-variant)}
  .item b{flex:1;min-width:0;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .item small{font-size:12px;color:var(--on-surface-variant);font-variant-numeric:tabular-nums}
  .item.on{background:var(--primary-container);color:var(--on-primary-container)}.item.on small,.item.on :global(svg){color:inherit}
  .up{display:flex;align-items:center;justify-content:center;gap:10px;height:52px;margin:0 12px 14px;padding:0 20px;border-radius:26px;background:var(--grad);color:var(--on-grad);font-size:15px;flex:none}.up:hover{filter:brightness(1.06)}.up b{font-weight:700}
  .grp{position:relative}.grp small{margin-right:36px}.ch{position:absolute;right:2px;top:1px;z-index:1}.ch :global(svg){transition:rotate .2s var(--ease)}.ch.shut :global(svg){rotate:-90deg}
  .s{color:var(--ok)}.s :global(svg){width:16px;height:16px}
  .sub{padding-left:14px;height:42px}.sub b{font-weight:500}
  .sub img,.sub i{width:28px;height:28px;border-radius:8px;flex:none;object-fit:cover}
  .sub i{display:grid;place-items:center;background:var(--hc);color:var(--ho)}.sub i :global(svg){width:17px;height:17px;color:inherit}
  .sub.on{background:var(--hc);color:var(--ho)}
  .foot{padding:12px;display:grid;gap:8px;border-top:var(--line)}
  .disk{padding:4px 8px}
  .dh{display:none}
  .disk p{margin:0 0 8px;color:var(--on-surface-variant)}.disk strong{color:var(--on-surface);font-weight:600}
  .meter{display:flex;gap:2px;height:8px;border-radius:4px;background:var(--surface-container-highest);overflow:hidden}
  .meter .c{background:var(--primary)}.meter .o{background:var(--outline)}
  .key{display:flex;flex-wrap:wrap;gap:2px 14px;margin-top:8px;font-size:12px;line-height:16px;color:var(--on-surface-variant)}
  .key span::before{content:'';display:inline-block;width:8px;height:8px;border-radius:4px;margin-right:6px}.key .c::before{background:var(--primary)}.key .o::before{background:var(--outline)}
  .acts{display:flex;align-items:center;gap:4px}.acts .icon.on{background:var(--primary-container);color:var(--on-primary-container)}.acts .btn{flex:1}.acts .btn.text{color:var(--on-surface-variant)}
  .scrim{display:none}
  @media(min-width:640px){
    .mini{width:80px}
    .mini .head{flex-direction:column;padding:14px 0 12px}
    .mini b,.mini small,.mini .ch,.mini .tag,.mini .s,.mini .disk p,.mini .key{display:none}
    .mini .bare{display:none}
    .mini h2{font-size:0;padding:8px 0 0;margin:8px 12px 0;border-top:var(--line)}
    .mini .item{justify-content:center;padding:0}
    .mini .up{padding:0;margin:0 14px 10px}
    .mini .acts{flex-direction:column}.mini .acts .btn{flex:none;width:44px;padding:0}.mini .acts .btn :global(svg){margin:0;width:24px;height:24px}
  }
  @media(min-width:640px) and (max-width:1099px){.side.open{position:fixed;left:0;box-shadow:var(--lift)}:global(.shell):has(.side.open){padding-left:80px}}
  @media(max-width:639px){
    .side{position:fixed;inset:0 auto 0 0;width:min(320px,88vw);border-radius:0 28px 28px 0;translate:-105% 0;visibility:hidden;transition:translate .3s var(--ease),visibility .3s}
    .side.open{translate:0 0;visibility:visible}
    .fold{display:none}.head{padding-left:20px}
  }
  @media(max-width:1099px){.scrim{display:block;position:fixed;inset:0;background:rgb(0 0 0/.55);z-index:15}}
</style>
