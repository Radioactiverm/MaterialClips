<script>
  import { mdiCloudUploadOutline, mdiFilmstrip, mdiControllerClassicOutline, mdiMenu } from '@mdi/js'
  import Icon from './Icon.svelte'
  import Library from './Library.svelte'
  import Cats from './Cats.svelte'
  import Upload from './Upload.svelte'
  import Settings from './Settings.svelte'
  import Setup from './Setup.svelte'
  import ShareDialog from './ShareDialog.svelte'
  import { add, stats } from './upload.svelte.js'
  import Side from './Side.svelte'
  import Logo from './Logo.svelte'
  import Clip from './Clip.svelte'
  import { api, hrefOf } from './lib.js'
  import { paint } from './look.js'
  let path = $state(location.pathname), search = $state(location.search)
  let me = $state(null), dlg = $state(), user = $state(''), pass = $state(''), err = $state(''), busy = $state(false), down = $state(false)
  let snack = $state(''), st, theme = $state(document.documentElement.dataset.theme)
  let cats = $state(null), sharing = $state(null), dragging = $state(0), disk = $state(null), open = $state(false), mini = $state(localStorage.mini === '1'), visit = $state(0)
  const code = $derived(path.match(/^\/c\/([A-Za-z0-9]+)/)?.[1])
  const kind = $derived(path.match(/^\/(games|tags|albums)$/)?.[1]), token = $derived(path.match(/^\/s\/([\w-]+)$/)?.[1])
  const known = $derived(code || kind || path === '/' || path === '/login')
  const setup = $derived(me?.setup && !code && !token)
  let badLink = $state(false), tryLogo = $state(null)
  // A share link opens its category; the server remembers it for this browser
  $effect(() => { if (token && me) api('/shared/' + token).then(s => { go(hrefOf(s), true); visit++ }).catch(() => badLink = true) })
  async function hello() {
    try { me = await api('/me'); down = false; if (path === '/login' && !me.admin && !me.setup) dlg.showModal() } catch { down = true }
  }
  hello()
  // Menu counts and free space follow every page change
  $effect(() => { visit; path; if (!me || me.setup) return; const adm = me.admin
    refresh()
    if (adm) api('/storage').then(d => disk = d).catch(() => {}); else disk = null })
  $effect(() => { try { localStorage.mini = mini ? '1' : '' } catch {} })
  $effect(() => { if (me && !code) document.title = me.setup ? 'Set up your site' : me.site })
  $effect(() => { if (me) paint(me) })
  const refresh = () => api('/categories').then(c => cats = c).catch(() => {})
  // Videos dropped anywhere go to the upload page
  const hasFiles = e => me?.admin && e.dataTransfer?.types.includes('Files')
  function dropped(e) { if (!hasFiles(e)) return; e.preventDefault(); dragging = 0; const n = add(e.dataTransfer.files, cats?.games ?? []); if (n) say(`Skipped ${n} ${n === 1 ? 'file that is' : 'files that are'} not a video`); if (path !== '/upload') go('/upload') }
  function go(url, replace) { history[replace ? 'replaceState' : 'pushState']({}, '', url); path = location.pathname; search = location.search; if (!replace) { visit++; open = false; scrollTo(0, 0) } }
  function click(e) {
    const a = e.target.closest('a[data-link]')
    if (a && !e.ctrlKey && !e.metaKey && !e.shiftKey && e.button === 0) { e.preventDefault(); go(a.getAttribute('href')) }
  }
  function say(m) { snack = m; clearTimeout(st); st = setTimeout(() => snack = '', 4000) }
  async function login(e) {
    e.preventDefault(); busy = true; err = ''
    try { await api('/login', { json: { username: user, password: pass } }); me = await api('/me'); pass = ''; dlg.close(); if (path === '/login') go('/', true) }
    catch (x) { err = x.message } finally { busy = false }
  }
  async function logout() { try { await api('/logout', { method: 'POST' }); me = await api('/me'); if (path === '/settings') go('/', true) } catch (e) { say(e.message) } }
  async function born() { me = await api('/me'); go('/', true); visit++; say(`Welcome, ${me.username}. Your site is ready.`) }
  function flip() { theme = theme === 'dark' ? 'light' : 'dark'; document.documentElement.dataset.theme = theme; try { localStorage.theme = theme } catch {} }
  const signin = () => { open = false; err = ''; dlg.showModal() }
</script>
<svelte:window onpopstate={() => { path = location.pathname; search = location.search; visit++ }} onkeydown={e => { if (e.key === 'Escape') open = false }} onclick={click}
  ondragenter={e => { if (hasFiles(e)) dragging++ }} ondragleave={e => { if (hasFiles(e)) dragging = Math.max(0, dragging - 1) }} ondragover={e => { if (hasFiles(e)) e.preventDefault() }} ondrop={dropped}
  onbeforeunload={e => { if (stats.busy) e.preventDefault() }} />
{#if down}<div class="empty"><h2>The server isn't answering</h2><p>Check that it is running, then try again.</p><button class="btn tonal" onclick={hello}>Try again</button></div>
{:else if setup}<Setup needsCode={me.setup_code} done={born} />
{:else if me}
<div class="shell">
  <Side site={me.site} logo={tryLogo ?? me.logo} admin={me.admin} user={me.username} {path} {search} {cats} {disk} {theme} bind:open bind:mini {flip} {signin} signout={logout} />
  <div class="page">
    <a class="top" href="/" data-link><Logo logo={tryLogo ?? me.logo} />{me.site}</a>
    {#if code}{#key code + me.admin}<Clip {code} admin={me.admin} albums={cats?.albums ?? []} games={cats?.games ?? []} inside={visit > 0} {refresh} {go} {say} />{/key}
    {:else if kind}<Cats {kind} {cats} admin={me.admin} share={c => sharing = c} {refresh} {go} {say} />
    {:else if path === '/upload' && me.admin}<Upload {cats} rules={me.upload} {say} />
    {:else if path === '/settings' && me.admin}<Settings {me} user={me.username} changed={async () => me = await api('/me')} {theme} {flip} {say} showLogo={l => tryLogo = l} />
    {:else if path === '/upload' || path === '/settings'}<div class="empty"><h2>Sign in first</h2><p>Only the owner of this site can open this page.</p><button class="btn filled" onclick={signin}>Sign in</button></div>
    {:else if token && badLink}<div class="empty"><h2>This share link no longer works</h2><p>Ask for a new one, or look at the clips everyone can see.</p><a class="btn tonal" href="/" data-link>See public clips</a></div>
    {:else if token}<!-- opening -->
    {:else if known}{#key `${me.admin} ${visit}`}<Library admin={me.admin} site={me.site} tagline={me.tagline} {search} {cats} share={c => sharing = c} {refresh} {go} {say} />{/key}
    {:else}<div class="empty"><h2>This page doesn't exist</h2><p>The address may be mistyped, or the clip was deleted.</p><a class="btn tonal" href="/" data-link>See all clips</a></div>{/if}
  </div>
</div>
<nav class="bottom" aria-label="Main">
  <a href="/" data-link class:on={path === '/'} aria-current={path === '/' ? 'page' : undefined}><span><Icon d={mdiFilmstrip} /></span>Clips</a>
  <a href="/games" data-link class:on={kind} aria-current={kind ? 'page' : undefined}><span><Icon d={mdiControllerClassicOutline} /></span>Browse</a>
  {#if me.admin}<a href="/upload" data-link class:on={path === '/upload'} aria-current={path === '/upload' ? 'page' : undefined}><span><Icon d={mdiCloudUploadOutline} /></span>{stats.busy ? `${stats.pct}%` : 'Upload'}</a>{/if}
  <button onclick={() => open = true} aria-expanded={open}><span><Icon d={mdiMenu} /></span>Menu</button>
</nav>
{/if}
<dialog bind:this={dlg}>
  <h2>Sign in</h2>
  <form onsubmit={login}>
    <label class="field">Username<input bind:value={user} autocomplete="username" autocapitalize="none" spellcheck="false" required /></label>
    <label class="field">Password<input type="password" bind:value={pass} autocomplete="current-password" required /></label>
    {#if err}<p class="err" role="alert">{err}</p>{/if}
    <div class="row"><button type="button" class="btn text" onclick={() => dlg.close()}>Cancel</button><button class="btn filled" disabled={busy}>Sign in</button></div>
  </form>
</dialog>
{#if sharing}<ShareDialog cat={sharing} close={() => sharing = null} changed={refresh} {say} />{/if}
{#if dragging}<div class="drop"><div><Icon d={mdiCloudUploadOutline} />Drop videos to upload</div></div>{/if}
{#if snack}<div class="snack" role="status">{snack}</div>{/if}
<style>
  .top{display:none;align-items:center;gap:10px;padding:16px 16px 4px;font-size:18px;line-height:24px;font-weight:700;width:fit-content}.top :global(svg){color:var(--primary)}
  .drop{position:fixed;inset:0;z-index:60;background:rgb(0 0 0/.6);display:grid;place-items:center;pointer-events:none}
  .drop div{display:grid;justify-items:center;gap:12px;padding:48px 64px;border-radius:28px;background:var(--primary-container);color:var(--on-primary-container);font-size:22px;line-height:28px;font-weight:600}
  .bottom{display:none}
  @media(max-width:639px){
    .top{display:flex}
    .bottom{display:flex;position:fixed;inset:auto 0 0;z-index:12;height:var(--navh);padding:8px 8px env(safe-area-inset-bottom);background:var(--surface-container);border-top:var(--line)}
    .bottom>*{flex:1;display:flex;flex-direction:column;align-items:center;gap:4px;padding:0;font-size:12px;line-height:16px;font-weight:600;color:var(--on-surface-variant)}
    .bottom span{display:grid;place-items:center;width:60px;height:32px;border-radius:16px;transition:background .2s var(--ease)}
    .bottom .on{color:var(--on-surface)}.bottom .on span{background:var(--primary-container);color:var(--on-primary-container)}
  }
</style>
