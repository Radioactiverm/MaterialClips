<script>
  import { mdiPaletteOutline, mdiCloudUploadOutline, mdiMonitorArrowDown, mdiShieldAccountOutline, mdiCheck, mdiContentCopy, mdiKeyVariant } from '@mdi/js'
  import Icon from './Icon.svelte'
  import Password from './Password.svelte'
  import { api, copyText, date } from './lib.js'
  let { user, changed, say } = $props()
  const ACCENTS = { green: 'Green', violet: 'Violet', teal: 'Teal', amber: 'Amber' }
  let s = $state(null), was = $state.raw({}), err = $state(''), busy = $state(''), wrong = $state({})
  let name = $derived(user), nameNow = $state(''), pass = $state(''), confirm = $state(''), ok = $state(false), passNow = $state(''), token = $state('')
  const take = d => { s = { ...d }; was = d }
  const load = () => api('/settings').then(d => { take(d); err = '' }).catch(e => err = e.message)
  load()
  const diff = keys => s ? Object.fromEntries(keys.filter(k => s[k] !== was[k]).map(k => [k, s[k]])) : {}
  const LOOK = ['site_title', 'tagline', 'accent', 'public_url'], UP = ['default_public', 'max_upload_gb', 'share_max_mb']
  const look = $derived(diff(LOOK)), up = $derived(diff(UP)), any = o => Object.keys(o).length > 0
  async function run(id, f) { busy = id; wrong = {}; try { await f() } catch (e) { wrong = { [id]: e.message } } finally { busy = '' } }
  const save = (id, part) => e => { e.preventDefault(); run(id, async () => {
    const d = await api('/settings', { method: 'PATCH', json: part }), keep = $state.snapshot(s)
    was = d; s = { ...d, ...Object.fromEntries([...LOOK, ...UP].filter(k => !(k in part)).map(k => [k, keep[k]])) }
    await changed(); say('Settings saved') }) }
  const rename = e => { e.preventDefault(); run('name', async () => { await api('/account', { method: 'PATCH', json: { current_password: nameNow, username: name } }); nameNow = ''; await changed(); say('Username changed') }) }
  const repass = e => { e.preventDefault(); run('pass', async () => { await api('/account', { method: 'PATCH', json: { current_password: passNow, new_password: pass, confirm } }); passNow = pass = confirm = ''; say('Password changed. Other devices are signed out.') }) }
  const others = () => run('out', async () => { const n = (await api('/sessions', { method: 'DELETE' })).signed_out; say(n ? `Signed out ${n} other ${n === 1 ? 'device' : 'devices'}` : 'No other device was signed in') })
  const make = () => run('token', async () => { const d = await api('/settings/upload-token', { method: 'POST' }); token = d.token; s.upload_token = d.upload_token })
</script>
<svelte:window onbeforeunload={e => { if (any(look) || any(up)) e.preventDefault() }} />
{#snippet head(d, title, text)}<header><span><Icon {d} /></span><div><h2>{title}</h2><p>{text}</p></div></header>{/snippet}
{#snippet bad(id)}{#if wrong[id]}<p class="err" role="alert">{wrong[id]}</p>{/if}{/snippet}
<main>
  <h1>Settings</h1>
  {#if err}<div class="empty"><p>{err}</p><button class="btn tonal" onclick={load}>Try again</button></div>
  {:else if s}
    <section>
      {@render head(mdiPaletteOutline, 'Site', 'What visitors see at the top and in link previews')}
      <form class="panel" onsubmit={save('look', look)}>
        <label class="field">Name<input bind:value={s.site_title} maxlength="60" required /></label>
        <label class="field">Tagline<input bind:value={s.tagline} maxlength="160" placeholder="Optional, shown under the name" /></label>
        <fieldset><legend>Colour</legend>{#each Object.entries(ACCENTS) as [k, label] (k)}<label class="acc {k}" class:on={s.accent === k}><input type="radio" name="accent" value={k} bind:group={s.accent} /><i>{#if s.accent === k}<Icon d={mdiCheck} />{/if}</i>{label}</label>{/each}</fieldset>
        <label class="field">Site address<input type="url" bind:value={s.public_url} placeholder={location.origin} required /><small>Links you copy or share start with this address.</small></label>
        {@render bad('look')}
        <div class="row"><button class="btn filled" disabled={busy === 'look' || !any(look)}>Save site</button></div>
      </form>
    </section>
    <section>
      {@render head(mdiCloudUploadOutline, 'Uploads', 'Starting values for new clips and how they are stored')}
      <form class="panel" onsubmit={save('up', up)}>
        <label class="sw"><span class="grow"><b>New clips are public</b><small>{s.default_public ? 'Everyone can find new clips on the site, including ones your PC uploads by itself' : 'New clips stay private until you make them public'}</small></span><input type="checkbox" role="switch" bind:checked={s.default_public} /></label>
        <div class="two">
          <label class="field">Largest upload, in GB<input type="number" min="0.1" max="100" step="any" bind:value={s.max_upload_gb} required /></label>
          <label class="field">Largest shared video, in MB<input type="number" min="8" max="2000" step="any" bind:value={s.share_max_mb} required /></label>
        </div>
        <p class="note">Above that size, visitors and chat apps get a smaller copy. The original always stays untouched. A new size applies to clips you add or edit from now on.</p>
        {@render bad('up')}
        <div class="row"><button class="btn filled" disabled={busy === 'up' || !any(up)}>Save uploads</button></div>
      </form>
    </section>
    <section>
      {@render head(mdiMonitorArrowDown, 'PC recorder', 'The token lets your gaming PC upload clips by itself')}
      <div class="panel">
        {#if token}<label class="field">New token<span class="copy"><input readonly value={token} onfocus={e => e.target.select()} /><button type="button" class="icon float" onclick={async () => say(await copyText(token) ? 'Token copied' : 'Select the token and copy it')} aria-label="Copy the token"><Icon d={mdiContentCopy} /></button></span></label>
          <p class="note">Save it now to <code>~/.config/clips-companion/token</code> on the PC. It won't be shown again.</p>
        {:else}<p class="note">{s.upload_token.source === 'settings' ? `The current token was made on ${date(s.upload_token.created_at)}. A new one replaces it, and the PC has to get the new one.` : s.upload_token.source === 'env' ? 'The token from the .env file on the server is in use. Making one here replaces it.' : 'There is no token yet, so only you can upload, after signing in.'} It can only add clips: not see, change or delete them.</p>{/if}
        {@render bad('token')}
        <div class="row"><button class="btn tonal" onclick={make} disabled={busy === 'token'}><Icon d={mdiKeyVariant} />{s.upload_token.source ? 'Replace the token' : 'Make a token'}</button></div>
      </div>
    </section>
    <section>
      {@render head(mdiShieldAccountOutline, 'Account', 'Both changes need your current password')}
      <form class="panel" onsubmit={rename}>
        <h3>Username</h3>
        <label class="field">Username<input bind:value={name} autocomplete="username" autocapitalize="none" spellcheck="false" minlength="3" maxlength="32" required /></label>
        <label class="field">Current password<input type="password" bind:value={nameNow} autocomplete="current-password" required /></label>
        {@render bad('name')}
        <div class="row"><button class="btn filled" disabled={busy === 'name' || !nameNow || name.trim() === user}>Change username</button></div>
      </form>
      <form class="panel" onsubmit={repass}>
        <h3>Password</h3>
        <label class="field">Current password<input type="password" bind:value={passNow} autocomplete="current-password" required /></label>
        <Password bind:value={pass} bind:confirm bind:ok {user} label="New password" again="Repeat the new password" />
        {@render bad('pass')}
        <div class="row"><button class="btn filled" disabled={busy === 'pass' || !ok || !passNow}>Change password</button></div>
      </form>
      <div class="panel line"><div class="grow"><h3>Other devices</h3><p class="note">Sign out everywhere except this browser.</p>{@render bad('out')}</div><button class="btn tonal" onclick={others} disabled={busy === 'out'}>Sign out others</button></div>
    </section>
  {/if}
</main>
<style>
  main{max-width:760px;margin:auto;padding:28px 24px 72px;display:grid;gap:36px}
  h1{font-size:30px;line-height:36px;font-weight:700}h3{font-size:16px;line-height:24px;font-weight:600}
  section{display:grid;gap:12px}
  header{display:flex;gap:14px;align-items:center;padding:0 4px}header span{display:grid;place-items:center;width:44px;height:44px;border-radius:14px;background:var(--surface-container-high);color:var(--primary);flex:none}
  h2{font-size:17px;line-height:22px;font-weight:600}header p,.note{color:var(--on-surface-variant)}.note{line-height:21px}
  .panel{display:grid;gap:18px}.line{display:flex;align-items:center;gap:16px;flex-wrap:wrap}
  .two{display:grid;grid-template-columns:1fr 1fr;gap:16px}
  fieldset{border:0;margin:0;padding:0;display:grid;grid-template-columns:repeat(4,1fr);gap:10px;min-width:0}legend{padding:0 0 8px;color:var(--on-surface-variant);font-size:13px;line-height:18px;font-weight:500}
  .acc{position:relative;display:grid;justify-items:center;gap:8px;padding:14px 8px 10px;border-radius:16px;border:2px solid var(--outline-variant);background:var(--surface-container-high);font-weight:600;font-size:13px;cursor:pointer}.acc.on{border-color:var(--primary)}
  .acc input{position:absolute;inset:0;opacity:0;margin:0;cursor:pointer}.acc:has(:focus-visible){outline:3px solid var(--primary);outline-offset:2px}
  .acc i{display:grid;place-items:center;width:36px;height:36px;border-radius:50%;color:#1d1b20}.acc i :global(svg){width:20px;height:20px}
  .violet i{background:linear-gradient(135deg,#d0bcff,#a881fc)}.green i{background:linear-gradient(135deg,#61e054,#3cbe35)}.teal i{background:linear-gradient(135deg,#7ad6d2,#57b4b1)}.amber i{background:linear-gradient(135deg,#ffba30,#da9a00)}
  .copy{display:flex;gap:8px;align-items:center}.copy input{font-family:ui-monospace,monospace;font-size:14px}
  code{background:var(--surface-container-highest);border-radius:6px;padding:2px 6px;overflow-wrap:anywhere}
  @media(max-width:639px){main{padding:12px 16px 40px;gap:28px}h1{font-size:26px;line-height:32px}.panel{padding:20px 16px;border-radius:24px}.two{grid-template-columns:1fr}fieldset{grid-template-columns:1fr 1fr}.row .btn{flex:1}}
</style>
