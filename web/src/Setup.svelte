<script>
  import { mdiRadioactive } from '@mdi/js'
  import { untrack } from 'svelte'
  import Icon from './Icon.svelte'
  import Password from './Password.svelte'
  import { api } from './lib.js'
  let { needsCode, done } = $props()
  // The installer puts the setup code behind the #, which browsers never send to a server
  let code = $state(decodeURIComponent(location.hash.slice(1)))
  const ask = untrack(() => needsCode && !code)
  let user = $state(''), pass = $state(''), confirm = $state(''), ok = $state(false), err = $state(''), busy = $state(false), codeBad = $state(false)
  const named = $derived(/^[A-Za-z0-9][A-Za-z0-9._-]{2,31}$/.test(user.trim()))
  async function save(e) {
    e.preventDefault(); busy = true; err = ''
    try { await api('/setup', { json: { username: user, password: pass, confirm, code } }); history.replaceState({}, '', '/'); await done() }
    catch (x) { if (x.status === 403) return location.replace('/'); err = x.message; codeBad ||= x.status === 401 } finally { busy = false }
  }
</script>
<main>
  <form class="panel" onsubmit={save}>
    <span class="mark"><Icon d={mdiRadioactive} /></span>
    <h1>Create your admin account</h1>
    <p>This account uploads, edits and shares the clips on this site. There is only one, and this page closes for good once you create it.</p>
    <label class="field">Username<input bind:value={user} autocomplete="username" autocapitalize="none" spellcheck="false" minlength="3" maxlength="32" required />
      {#if user && !named}<small class="err">Use 3 to 32 letters, digits, dots, dashes or underscores.</small>{/if}</label>
    <Password bind:value={pass} bind:confirm bind:ok {user} />
    {#if ask || codeBad}<label class="field">Setup code<input bind:value={code} autocomplete="off" autocapitalize="none" spellcheck="false" required /><small>The installer printed it. It is also SETUP_CODE in the .env file on the server.</small></label>{/if}
    {#if err}<p class="err" role="alert">{err}</p>{/if}
    <button class="btn filled" disabled={busy || !ok || !named || (needsCode && !code)}>{busy ? 'Creating…' : 'Create account'}</button>
  </form>
</main>
<style>
  main{min-height:100dvh;display:grid;place-items:center;padding:24px 16px}
  form{width:min(480px,100%);display:grid;gap:18px;padding:32px}
  .mark{display:grid;place-items:center;width:56px;height:56px;border-radius:50%;background:var(--grad);color:var(--on-grad)}.mark :global(svg){width:30px;height:30px}
  h1{font-size:26px;line-height:32px;font-weight:700}
  p{color:var(--on-surface-variant);line-height:21px;margin-top:-8px}p.err{color:var(--error);margin:0}
  .btn{min-height:52px;border-radius:26px;font-size:16px}
  @media(max-width:480px){form{padding:24px 20px}}
</style>
