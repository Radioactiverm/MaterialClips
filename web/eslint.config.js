import js from '@eslint/js'
import svelte from 'eslint-plugin-svelte'
import globals from 'globals'
export default [
  { ignores: ['node_modules/', '../server/static/'] },
  js.configs.recommended,
  ...svelte.configs.recommended,
  { languageOptions: { globals: { ...globals.browser, ...globals.node } } },
  { rules: {
    'no-empty': ['error', { allowEmptyCatch: true }],
    'no-unused-expressions': 'off',                     // "visit; path;" names what an effect depends on
    'svelte/no-navigation-without-resolve': 'off',      // SvelteKit only
    'svelte/prefer-svelte-reactivity': 'off',
  } },
]
