<script>
  import { mdiCloudUploadOutline, mdiClose, mdiRefresh, mdiCheckCircle, mdiAlertCircleOutline } from '@mdi/js'
  import Icon from './Icon.svelte'
  import { size } from './lib.js'
  import { untrack } from 'svelte'
  import { queue, stats, add, drop, start, retry } from './upload.svelte.js'
  let { cats, rules, say } = $props()
  let game = $state(''), tags = $state(''), album = $state(''), pub = $state(untrack(() => rules.public)), pick = $state()
  const fresh = $derived(queue.filter(u => u.state === 'new')), rest = $derived(queue.filter(u => u.state !== 'new'))
  const pct = u => Math.floor(u.sent / u.size * 100)
  const label = u => ({ wait: 'Waiting', hash: `Checking ${pct(u)}%`, send: `Uploading ${pct(u)}%`, finish: 'Finishing', done: u.dup ? 'Already on the site' : 'Uploaded', error: u.error })[u.state]
  function take(l) { const fits = [...l].filter(f => f.size <= rules.max_gb * 1024 ** 3); if (fits.length < l.length) say(`Files over ${rules.max_gb} GB are skipped. You can raise the limit in Settings.`); const n = add(fits, cats?.games ?? []); if (n) say(`Skipped ${n} ${n === 1 ? 'file that is' : 'files that are'} not a video`) }
  function go(e) { e.preventDefault(); start({ game, tags: tags.split(',').map(s => s.trim()).filter(Boolean), albums: album ? [album] : [], public: pub }) }
</script>
<main>
  <h1>Upload clips</h1>
  <button class="zone" class:small={queue.length} onclick={() => pick.click()}><span><Icon d={mdiCloudUploadOutline} /></span><b>Choose videos or drop them here</b><small>MP4, MKV, MOV, WebM or M4V, up to {rules.max_gb} GB each</small></button>
  <input bind:this={pick} type="file" multiple hidden accept="video/*,.mkv" onchange={() => { take(pick.files); pick.value = '' }} />
  {#if fresh.length}
    <form onsubmit={go}>
      <ul>
        {#each fresh as u (u.id)}
          <li class="new"><div class="fn"><b>{u.name}</b><small>{size(u.size)}</small></div>
            <label class="field">Title<input bind:value={u.title} maxlength="200" placeholder="Game and date" /></label>
            <label class="field">Game<input bind:value={u.game} maxlength="80" list="games" placeholder={game || 'Same as below'} /></label>
            <button type="button" class="icon" onclick={() => drop(u)} aria-label="Remove {u.name}"><Icon d={mdiClose} /></button></li>
        {/each}
      </ul>
      <div class="all">
        <h2>For all of these</h2>
        <div class="cols">
          <label class="field">Game<input bind:value={game} maxlength="80" list="games" placeholder="Uncategorized" /></label>
          <label class="field">Tags, separated by commas<input bind:value={tags} placeholder={cats?.tags.slice(0, 2).map(t => t.name).join(', ')} /></label>
          <label class="field">Album<select bind:value={album}><option value="">None</option>{#each cats?.albums ?? [] as a (a.key)}<option value={a.key}>{a.name}</option>{/each}</select></label>
        </div>
        <div class="end"><label class="sw"><input type="checkbox" role="switch" bind:checked={pub} /><span><b>Public</b><small>{pub ? 'Everyone can find these clips on the site' : 'Only you, and people you share them with'}</small></span></label>
          <button class="btn filled"><Icon d={mdiCloudUploadOutline} />Upload {fresh.length} {fresh.length === 1 ? 'clip' : 'clips'}</button></div>
      </div>
      <datalist id="games">{#each cats?.games ?? [] as g (g.name)}<option value={g.name}></option>{/each}</datalist>
    </form>
  {/if}
  {#if rest.length}
    <ul aria-label="Uploads">
      {#each rest as u (u.id)}
        <li class="st {u.state}"><div class="fn"><b>{u.title || u.name}</b><small role={u.state === 'error' ? 'alert' : undefined}>{label(u)}</small></div>
          {#if u.state === 'done'}<Icon d={mdiCheckCircle} /><a class="btn tonal" href="/c/{u.code}" data-link>Open clip</a>
          {:else if u.state === 'error'}<Icon d={mdiAlertCircleOutline} /><button class="btn tonal" onclick={() => retry(u)}><Icon d={mdiRefresh} />Try again</button>{/if}
          {#if ['done', 'error', 'wait'].includes(u.state)}<button class="icon" onclick={() => drop(u)} aria-label="Remove {u.name} from the list"><Icon d={mdiClose} /></button>{/if}
          {#if ['hash', 'send', 'finish'].includes(u.state)}<div class="pr" class:h={u.state === 'hash'} role="progressbar" aria-label={u.name} aria-valuenow={pct(u)} aria-valuemin="0" aria-valuemax="100"><i style="width:{pct(u)}%"></i></div>{/if}</li>
      {/each}
    </ul>
    {#if stats.busy}<p class="hint">You can keep browsing here while clips upload. Leave this tab open.</p>{/if}
  {/if}
</main>
<style>
  main{max-width:1080px;margin:auto;padding:24px 24px 64px;display:grid;gap:20px}
  h1{font-size:30px;line-height:36px;font-weight:700}
  .zone{display:grid;justify-items:center;gap:8px;padding:56px 24px;border-radius:28px;border:2px dashed var(--outline);background:var(--surface-container-low)}
  .zone:hover{background:var(--surface-container);border-color:var(--primary)}
  .zone span{display:grid;place-items:center;width:64px;height:64px;border-radius:50%;background:var(--grad);color:var(--on-grad);margin-bottom:8px}
  .zone span :global(svg){width:32px;height:32px}.zone b{font-size:18px;line-height:24px;font-weight:600}.zone small{color:var(--on-surface-variant);font-size:14px}
  .zone.small{padding:20px}.zone.small span{display:none}
  form{display:grid;gap:20px}ul{list-style:none;margin:0;padding:0;display:grid;gap:8px}
  li{background:var(--surface-container);border:var(--line);border-radius:20px;padding:14px 12px 14px 20px;display:flex;align-items:center;gap:12px;position:relative;overflow:hidden}
  .new{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr) minmax(0,.8fr) 40px}
  .fn{flex:1;min-width:0;display:grid}.fn b{font-weight:500;font-size:16px;line-height:24px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.fn small{color:var(--on-surface-variant)}
  .done>:global(svg){color:var(--ok)}.error>:global(svg),.error .fn small{color:var(--error)}
  .pr{position:absolute;inset:auto 0 0;height:4px;background:var(--surface-container-highest)}.pr i{display:block;height:100%;background:var(--primary);transition:width .3s}.pr.h i{background:var(--tertiary)}
  .all{background:var(--surface-container);border:var(--line);border-radius:28px;padding:20px 24px 24px;display:grid;gap:16px}h2{font-size:18px;line-height:24px;font-weight:600}
  .cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}
  .end{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
  .hint{color:var(--on-surface-variant)}
  @media(max-width:760px){.new{grid-template-columns:minmax(0,1fr) 40px}.new .field{grid-column:1/-1;margin-right:8px}.new .icon{grid-row:1;grid-column:2}.cols{grid-template-columns:1fr}.st .btn{padding:0 16px}}
  @media(max-width:600px){main{padding:8px 16px 48px}h1{font-size:26px;line-height:32px}.end .btn{width:100%}}
</style>
