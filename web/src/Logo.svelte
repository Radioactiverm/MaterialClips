<script>
  import { mdiRadioactive } from '@mdi/js'
  import Icon from './Icon.svelte'
  let { logo } = $props()   // "default", "none", or the address of a picture
</script>
{#if logo === 'default'}<Icon d={mdiRadioactive} />{:else if logo !== 'none'}<img class="own-logo" src={logo} alt="" />{/if}
