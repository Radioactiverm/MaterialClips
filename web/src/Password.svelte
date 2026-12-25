<script>
  // Two password fields with the rules ticking off while you type
  import { mdiCheckCircle, mdiCircleOutline, mdiEyeOutline, mdiEyeOffOutline } from '@mdi/js'
  import Icon from './Icon.svelte'
  import { passwordRules } from './lib.js'
  let { value = $bindable(''), confirm = $bindable(''), ok = $bindable(false), user = '', label = 'Password', again = 'Repeat the password' } = $props()
  let show = $state(false)
  const id = $props.id()
  const rules = $derived([...passwordRules(value, user), { text: 'Both passwords are the same', ok: !!value && value === confirm }])
  $effect(() => { ok = rules.every(r => r.ok) })
</script>
<div class="field"><label for="{id}a">{label}</label><div class="eye"><input id="{id}a" type={show ? 'text' : 'password'} bind:value autocomplete="new-password" maxlength="200" aria-describedby="{id}r" required />
  <button type="button" class="icon" onclick={() => show = !show} aria-pressed={show} aria-label={show ? 'Hide the password' : 'Show the password'}><Icon d={show ? mdiEyeOffOutline : mdiEyeOutline} /></button></div></div>
<label class="field">{again}<input type={show ? 'text' : 'password'} bind:value={confirm} autocomplete="new-password" maxlength="200" required /></label>
<ul id="{id}r">{#each rules as r (r.text)}<li class:ok={r.ok}><Icon d={r.ok ? mdiCheckCircle : mdiCircleOutline} />{r.text}<span class="vh">{r.ok ? '(done)' : '(not yet)'}</span></li>{/each}</ul>
<style>
  .eye{position:relative}.eye input{padding-right:56px}.eye .icon{position:absolute;right:4px;top:4px}
  ul{list-style:none;margin:0;padding:0;display:grid;gap:6px;color:var(--on-surface-variant);font-size:13px;line-height:18px}
  li{display:flex;gap:8px;align-items:center}li :global(svg){width:18px;height:18px}li.ok{color:var(--on-surface)}li.ok :global(svg){color:var(--ok)}
</style>
