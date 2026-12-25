// Plays the silent video together with its separate audio tracks.
// Short clips: all tracks are decoded and started on one AudioContext clock, so they cannot drift apart.
// Long clips: one <audio> per track (decoding would need gigabytes), nudged back when they drift.
export class Mixer {
  constructor(video, tracks, duration) {
    this.video = video; this.tracks = tracks
    this.ctx = new AudioContext({ latencyHint: 'playback' })
    this.master = this.ctx.createGain(); this.master.connect(this.ctx.destination)
    this.gains = tracks.map(() => { const g = this.ctx.createGain(); g.connect(this.master); return g })
    this.meters = this.gains.map(g => { const a = this.ctx.createAnalyser(); a.fftSize = 1024; g.connect(a); return a })
    this.buf = new Float32Array(1024)
    this.long = duration * tracks.length > 900
    this.sources = []; this.dead = false
    this.on = { playing: () => this.start(), pause: () => this.stop(), waiting: () => this.stop(), seeking: () => this.stop(), ended: () => this.stop(),
      seeked: () => { if (!video.paused) this.start() } }
    for (const k in this.on) video.addEventListener(k, this.on[k])
    this.timer = setInterval(() => this.sync(), 400)
  }
  async load() {
    if (this.long) {
      this.els = this.tracks.map((t, i) => { const a = new Audio(t.url); a.preload = 'auto'; this.ctx.createMediaElementSource(a).connect(this.gains[i]); return a })
      return
    }
    this.buffers = await Promise.all(this.tracks.map(async t => {
      const r = await fetch(t.url); if (!r.ok) throw new Error('Could not load the audio tracks')
      return this.ctx.decodeAudioData(await r.arrayBuffer())
    }))
    if (!this.dead && !this.video.paused) this.start()
  }
  start() {
    if (this.dead) return
    this.ctx.resume()
    if (this.els) { for (const a of this.els) { a.currentTime = this.video.currentTime; a.play().catch(() => {}) } return }
    if (!this.buffers) return
    this.stop()
    const at = this.ctx.currentTime + .02, off = this.video.currentTime + .02
    this.t0 = at - off
    this.sources = this.buffers.map((b, i) => { const s = this.ctx.createBufferSource(); s.buffer = b; s.connect(this.gains[i]); if (off < b.duration) s.start(at, off); return s })
  }
  stop() {
    this.els?.forEach(a => a.pause())
    for (const s of this.sources) { try { s.stop() } catch {} s.disconnect() }
    this.sources = []
  }
  sync() {
    if (this.video.paused || this.video.seeking || this.dead) return
    if (this.els) { for (const a of this.els) if (Math.abs(a.currentTime - this.video.currentTime) > .12) a.currentTime = this.video.currentTime; return }
    if (this.sources.length && Math.abs(this.ctx.currentTime - this.t0 - this.video.currentTime) > .09) this.start()
  }
  setGain(i, v) { this.gains[i].gain.setTargetAtTime(v, this.ctx.currentTime, .015) }
  setMaster(v) { this.master.gain.setTargetAtTime(v, this.ctx.currentTime, .015) }
  level(i) { this.meters[i].getFloatTimeDomainData(this.buf); let p = 0; for (const x of this.buf) p = Math.max(p, Math.abs(x)); return p }
  destroy() { this.dead = true; clearInterval(this.timer); this.stop(); for (const k in this.on) this.video.removeEventListener(k, this.on[k]); this.els?.forEach(a => a.src = ''); this.ctx.close() }
}
