// Fingerprints a file off the main thread: one for the whole file, one per chunk.
// Written in JS because crypto.subtle can't hash in steps and is missing on plain http addresses.
import { sha256 } from '@noble/hashes/sha2.js'
const hex = b => Array.from(b, x => x.toString(16).padStart(2, '0')).join('')
onmessage = async ({ data: { file, chunk } }) => {
  try {
    const all = sha256.create(), parts = []
    for (let a = 0; a < file.size; a += chunk) {
      const b = new Uint8Array(await file.slice(a, a + chunk).arrayBuffer())
      all.update(b); parts.push(hex(sha256(b)))
      postMessage({ at: Math.min(a + chunk, file.size) })
    }
    postMessage({ sha: hex(all.digest()), parts })
  } catch { postMessage({ error: "The file couldn't be read" }) }
}
