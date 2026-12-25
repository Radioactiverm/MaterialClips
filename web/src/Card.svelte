<script>
  // One clip in a grid. Resting the pointer on it (or tabbing to it) plays a few silent seconds.
  import { mdiCheck, mdiEarth, mdiLockOutline, mdiLinkVariant, mdiAlertCircleOutline, mdiProgressClock } from '@mdi/js'
  import { onDestroy } from 'svelte'
  import Icon from './Icon.svelte'
  import { copyText, date, dur, hue, views } from './lib.js'
  let { clip: c, admin = false, picking = false, picked = false, wide = false, tap, flip, say } = $props()
  let on = $state(false), shown = $state(false), at = $state(0), timer
  const calm = matchMedia('(prefers-reduced-motion:reduce)').matches || navigator.connection?.saveData
  const enter = e => { if (calm || !c.preview || picking || e.pointerType === 'touch') return; clearTimeout(timer); timer = setTimeout(() => on = true, 220) }
  const leave = () => { clearTimeout(timer); on = shown = false; at = 0 }
  onDestroy(() => clearTimeout(timer))
  const copy = async () => say(await copyText(c.url) ? 'Link copied' : c.url)
</script>
<article class="card hue" class:wide class:sel={picked} style="--h:{c.hue}" onpointerenter={enter} onpointerleave={leave}>
  <div class="thumb">
    {#if c.status === 'ready'}<img src={c.thumb} alt="" loading="lazy" decoding="async" />
      {#if on}<video class:shown src={c.preview} muted loop autoplay playsinline disablepictureinpicture onplaying={() => shown = true} ontimeupdate={e => at = e.target.currentTime / (e.target.duration || 1)}></video>{/if}
    {:else}<span class="state" class:err={c.status === 'error'}><Icon d={c.status === 'error' ? mdiAlertCircleOutline : mdiProgressClock} />{c.status === 'error' ? 'Processing failed' : 'Processing'}</span>{/if}
    {#if c.duration}<b class="len">{dur(c.duration)}</b>{/if}
    {#if shown}<i class="bar" style="scale:{at} 1"></i>{/if}
    {#if picking}<em>{#if picked}<Icon d={mdiCheck} />{/if}</em>{/if}
    {#if admin && !picking && flip}<button class="vis" class:pub={c.public} onclick={flip} aria-label="{c.title} is {c.public ? 'public' : 'private'}. Make it {c.public ? 'private' : 'public'}" title={c.public ? 'Everyone can find this clip. Click to make it private' : 'Only you and people with a link. Click to make it public'}><Icon d={c.public ? mdiEarth : mdiLockOutline} />{c.public ? 'Public' : 'Private'}</button>{/if}
  </div>
  <div class="text">
    <h3><a href="/c/{c.code}" data-link={picking ? undefined : ''} role={picking ? 'checkbox' : undefined} aria-checked={picking ? picked : undefined} onclick={tap} onfocus={e => { if (e.target.matches(':focus-visible')) enter(e) }} onblur={leave}>{c.title}</a></h3>
    {#if !picking}<button class="icon link" onclick={copy} aria-label="Copy the link to {c.title}" title="Copy link"><Icon d={mdiLinkVariant} /></button>{/if}
    <p><span class="badge">{c.game}</span><span>{date(c.recorded_at)}</span>{#if c.views}<span>{views(c.views)}</span>{/if}</p>
    {#if c.tags.length && !wide}<p class="tags">{#each c.tags as t (t)}<span class="hue" style="--h:{hue(t)}">#{t}</span>{/each}</p>{/if}
  </div>
</article>
<style>
  .card{position:relative;min-width:0}
  .thumb{position:relative;aspect-ratio:16/9;border-radius:16px;overflow:hidden;background:var(--surface-container)}
  .thumb::after{content:'';position:absolute;inset:0;border-radius:inherit;box-shadow:inset 0 0 0 1px rgb(255 255 255/.08);pointer-events:none}
  .card:hover .thumb,.card:focus-within .thumb{outline:2px solid var(--ha);outline-offset:3px}
  img,video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
  video{opacity:0;transition:opacity .2s}video.shown{opacity:1}
  .state{position:absolute;inset:0;display:grid;place-content:center;justify-items:center;gap:8px;color:var(--on-surface-variant);font-weight:500}.state.err{color:var(--error)}
  .len{position:absolute;right:8px;bottom:8px;padding:2px 7px;border-radius:7px;background:color-mix(in srgb,var(--label) 82%,transparent);color:var(--on-label);font-weight:600;font-size:12px;line-height:18px;font-variant-numeric:tabular-nums}
  .bar{position:absolute;inset:auto 0 0;height:4px;background:var(--primary);transform-origin:left}
  .vis{position:absolute;z-index:3;left:8px;top:8px;display:flex;align-items:center;gap:6px;height:28px;padding:0 10px 0 8px;border-radius:14px;background:color-mix(in srgb,var(--label) 82%,transparent);color:var(--on-label);font-size:12px;font-weight:600}.vis :global(svg){width:16px;height:16px}
  .vis::before{content:'';position:absolute;inset:-8px}
  .vis.pub{color:var(--label-public)}.vis:hover{background:var(--label)}
  em{position:absolute;left:10px;top:10px;width:32px;height:32px;border-radius:50%;border:2px solid var(--on-label);background:rgb(0 0 0/.5);display:grid;place-items:center;color:var(--on-primary)}
  .sel em{background:var(--primary);border-color:var(--primary)}.sel .thumb{outline:4px solid var(--primary)!important;outline-offset:0!important}
  .text{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 4px;padding:10px 0 0 2px;align-items:start}
  h3{font-size:15px;line-height:21px;font-weight:600;padding-top:2px}
  h3 a{display:-webkit-box;-webkit-line-clamp:2;line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere;outline-offset:4px}
  h3 a::after{content:'';position:absolute;inset:0;z-index:1}
  .link{z-index:2;grid-area:1/2/span 2;margin:-6px -8px -12px 0}.link :global(svg){width:20px;height:20px}
  p{grid-column:1;display:flex;flex-wrap:wrap;align-items:center;gap:4px 10px;color:var(--on-surface-variant);font-size:13px;line-height:18px;min-width:0}
  .tags{grid-column:1/-1;gap:2px 10px;font-weight:500}.tags span{color:var(--ha)}
  @media(min-width:1280px){
    .wide{display:grid;grid-template-columns:144px minmax(0,1fr);gap:12px}.wide .thumb{border-radius:12px;align-self:start}.wide .text{padding:0;align-content:start}.wide h3{font-size:14px;line-height:20px}.wide .link{display:none}
  }
</style>
