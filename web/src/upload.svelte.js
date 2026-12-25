// The queue lives outside the pages, so uploads keep going while you browse.
import { api } from './lib.js'
const CHUNK = 16 * 1024 * 1024
export const queue = $state([])
export const stats = {
  get busy() { return queue.some(u => ['wait', 'hash', 'send', 'finish'].includes(u.state)) },
  get left() { return queue.filter(u => ['wait', 'hash', 'send', 'finish'].includes(u.state)).length },
  get pct() { const q = queue.filter(u => u.state !== 'new' && u.state !== 'error'), n = q.reduce((s, u) => s + u.size, 0); return n ? Math.floor(q.reduce((s, u) => s + (u.state === 'done' ? u.size : u.sent), 0) / n * 100) : 0 },
}
const files = new Map(), jobs = new Map()
let id = 0, running = false
// "my_clip-2026-12-24.mp4" needs no title; "Funny ace.mp4" does
const nice = n => { const s = n.replace(/\.[^.]+$/, '').replace(/_/g, ' ').trim(); return /\d{4}[-.]?\d\d[-.]?\d\d|_from_|^(vid|mov|img|video|untitled)?[ \d()-]*$/i.test(s) || n.includes('_from_') ? '' : s }
const plain = s => s.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')
export function add(list, games) {
  let skipped = 0
  for (const f of list) {
    if (!/\.(mp4|mkv|mov|webm|m4v)$/i.test(f.name) || !f.size) { skipped++; continue }
    if (queue.some(u => u.state === 'new' && u.name === f.name && u.size === f.size)) continue
    const guess = games.map(g => g.name).filter(g => plain(g).length > 2 && plain(f.name).startsWith(plain(g))).sort((a, b) => b.length - a.length)[0]
    const u = { id: ++id, name: f.name, size: f.size, title: nice(f.name), game: guess ?? '', state: 'new', sent: 0, error: '', code: '', dup: false }
    files.set(u.id, f); queue.push(u)
  }
  return skipped
}
export function drop(u) { files.delete(u.id); jobs.delete(u.id); queue.splice(queue.findIndex(x => x.id === u.id), 1) }
export function start(shared) { for (const u of queue) if (u.state === 'new') { jobs.set(u.id, { ...shared, title: u.title, game: u.game || shared.game }); u.state = 'wait' } run() }
export function retry(u) { u.state = 'wait'; u.error = ''; u.sent = 0; run() }
async function run() {
  if (running) return; running = true
  for (let u; (u = queue.find(x => x.state === 'wait'));) {
    try { await send(u, files.get(u.id), jobs.get(u.id)); u.state = 'done'; files.delete(u.id) } catch (e) { u.state = 'error'; u.error = e.message }
  }
  running = false
}
function hash(u, file) {
  return new Promise((ok, no) => {
    const w = new Worker(new URL('./hash.worker.js', import.meta.url), { type: 'module' }), end = (f, v) => { w.terminate(); f(v) }
    w.onmessage = ({ data }) => data.error ? end(no, new Error(data.error)) : data.sha ? end(ok, data) : u.sent = data.at
    w.onerror = () => end(no, new Error("The file couldn't be read")); w.postMessage({ file, chunk: CHUNK })
  })
}
function put(url, body, sha, onprogress) {
  return new Promise((ok, no) => {
    const x = new XMLHttpRequest(); x.open('PUT', url); x.setRequestHeader('X-Chunk-SHA256', sha)
    x.upload.onprogress = e => onprogress(e.loaded)
    x.onload = () => { if (x.status < 300) return ok(); let m; try { m = JSON.parse(x.responseText).detail } catch {} no(Object.assign(new Error(m || `Upload failed (${x.status})`), { status: x.status })) }
    x.onerror = x.onabort = () => no(new Error('Connection lost')); x.send(body)
  })
}
async function send(u, file, meta) {
  u.state = 'hash'; u.sent = 0
  const h = await hash(u, file); u.sent = 0; u.state = 'send'
  const n = h.parts.length
  const r = await api('/uploads', { json: { filename: u.name, size: u.size, chunk_size: CHUNK, sha256: h.sha, metadata: { ...meta, file_time: Math.floor(file.lastModified / 1000) } } })
  if (!r.done) {
    const have = new Set(r.received), at = i => Math.min(CHUNK, u.size - i * CHUNK), live = Array(n).fill(0)
    have.forEach(i => live[i] = at(i)); const show = () => u.sent = live.reduce((a, b) => a + b, 0); show()
    for (let i = 0; i < n; i++) {
      if (have.has(i)) continue
      for (let t = 0; ; t++) {
        try { await put(`/api/uploads/${r.id}/${i}`, file.slice(i * CHUNK, i * CHUNK + CHUNK), h.parts[i], b => { live[i] = Math.min(b, at(i)); show() }); live[i] = at(i); show(); break }
        catch (e) { live[i] = 0; show(); if (t >= 5 || [401, 403, 404, 413, 507].includes(e.status)) throw e; await new Promise(f => setTimeout(f, 1000 * 2 ** t)) }
      }
    }
    u.state = 'finish'
    const d = await api(`/uploads/${r.id}/complete`, { method: 'POST' }); u.code = d.code; u.dup = !!d.duplicate
  } else { u.code = r.code; u.dup = true }
  u.sent = u.size
  if (u.dup && meta.albums.length) await api('/clips/bulk', { json: { codes: [u.code], add_album: meta.albums[0] } })
}
