// A 48 kHz guitar effect. The player, the WAV renderer and the audio worklet
// all run this same sample stream. No note grid, sequencer or samples.
const RATE = 48000
const voices = {
  Cavity: {spread: 1.2, depth: 80, contact: 50},
  Crystal: {spread: 1.2, bend: 35, octave: -1},
  Spread: {spread: 1.2, scoop: 85},
  Drop: {size: 50, lock: 0},
  Pool: {size: 84, lock: 0},
  Tuned: {size: 50, lock: .54},
  Ripple: {size: 50, lock: .27}
}

// Bandpass and quadrature outputs of one continuously driven state variable
// filter. The integrators keep their state when the center or damping moves.
class Band {
  constructor() {
    this.s1 = this.s2 = 0
  }
  tick(x, hz, width) {
    const g = Math.tan(Math.PI/RATE * Math.min(7800,hz))
    const band = (this.s1 + g*(x-this.s2))/(1+g*(width+g))
    const low = this.s2 + g*band
    this.s1 = 2*band - this.s1
    this.s2 = 2*low - this.s2
    this.low = low
    return width*band
  }
}

// Let the attack change the pitch of the string itself for an instant.
// Delay grows, then shrinks smoothly to zero. Fractional reads avoid
// stepping the pitch. The two channels share the same time trajectory.
class Scoop {
  constructor() {
    this.mid = new Float32Array(1024)
    this.side = new Float32Array(1024)
    this.pos = this.speed = this.delay = 0
  }
  tick(mid, side) {
    const k = this.pos
    this.mid[k] = mid
    this.side[k] = side
    this.pos = (k+1)&1023
    const delay = this.delay
    const i = (k-Math.floor(delay))&1023, j = (i-1)&1023
    const a = delay-Math.floor(delay)
    this.width = this.side[i] + a*(this.side[j]-this.side[i])
    this.delay = .99989*(this.delay+this.speed)
    this.speed *= .9986
    return this.mid[i] + a*(this.mid[j]-this.mid[i])
  }
}

// A bank of continuously vibrating modes. Each row gives the frequency
// ratio, strength, decay time in ms and position in the widening image.
// Close pairs beat against one another. The phases never reset on a pick.
class Crystal {
  constructor() {
    this.modes = [
      [1,.41,0,0], [1.002,.072,0,1], [1.997,.092,350,.6],
      [2.668,.144,330,-1], [2.681,.088,220,.48], [4.806,.202,186,.65],
      [4.832,.075,123,-.83], [6.078,.085,176,-1], [7.536,.167,142,.65],
      [10.71,.123,103,-.8], [14.27,.12,78,1], [18.848,.085,82,-.7],
      [23.865,.075,47,.4]
    ].map(([ratio,gain,ms,pan]) => ({
      ratio, gain, pan, decay:ms ? Math.exp(-1000/(RATE*ms)) : 0, level:1, phase:0
    }))
    // Give the pitch estimator 18 ms of the attack before the force arrives.
    this.delay = new Float64Array(Math.round(RATE*.018))
    this.head = this.last = this.edge = this.amp = this.force = 0
    this.base = this.settle = this.side = 0
  }
  tune(hz, jump, age) {
    // Once the pick has passed, a quick step can also be a quiet new note.
    // Follow it for a full 24 ms analysis window as the old note leaves.
    if (!this.base || jump>(age<.105 ? .16 : .018)) this.settle = 4
    if (this.settle || (age>.011 && age<.030)) this.base = hz
    if (this.settle) this.settle--
  }
  tick(input, string, open, knobs, audible) {
    const {age, pitch, motion} = string
    const x = this.delay[this.head]
    this.delay[this.head] = input
    this.head = (this.head+1)%this.delay.length
    this.edge += .009*(Math.abs(x-this.last)-this.edge)
    this.last = x
    this.amp += .005*(Math.abs(x)-this.amp)
    this.force += .012*(this.amp-this.force)

    // During a bend the lowest pair can flex while the upper modes move slowly.
    if (!this.base) return 0
    const bend = knobs.bend/100
    this.base += .000057*bend*(pitch-this.base)
    if (!audible) return 0
    const scale = knobs.octave===-1 ? .5 : 1
    const lower = this.base + bend*(pitch-this.base)
    const upper = this.base + bend**6*(pitch-this.base)
    const impact = clamp(.52+26*this.edge, .52,1.4)
    const hold = .15+.45*(open+.18*motion)
    const hit = Math.exp(-Math.max(0,age-.018)/.09)
    let mid = 0, side = 0
    for (const m of this.modes) {
      const hz = m.ratio*scale*(m.decay ? upper : lower)
      m.phase += 2*Math.PI*hz/RATE
      if (m.phase>=2*Math.PI) m.phase -= 2*Math.PI
      m.level = age<=.018 ? 1 : m.level*m.decay
      const weight = m.decay ? .75*(hold+1.13*impact*m.level) : .80+.15*hit
      const y = m.gain*Math.sin(m.phase)*weight*clamp((15400-hz)/4500,0,1)
      mid += y
      side += m.pan*y
    }
    // The entire sound follows the string, including the decay of each mode.
    this.side = .68*open*this.force*side
    return this.force*mid
  }
}

// The string supplies the pitch. Movement relative to its recent pitch
// controls the tone, with a slower response for the stereo image.
class BendVoice {
  constructor() {
    this.body = new Band()
    this.upper = new Band()
    this.lines = [189,283,419,521].map(n => ({samples:new Float32Array(n), pos:0}))
    this.base = this.previous = this.depth = this.contact = 0
    this.motion = this.spread = this.amp = this.dc = this.side = 0
  }
  track(string, age) {
    const hz = string.target
    // Ignore the settling pitch at a pick and discontinuities between notes.
    // The pitch estimate arrives about every 6 ms, ahead of the delayed audio.
    const settling = age<.036 || string.age<.024
    if (settling || !this.previous || Math.abs(hz/this.previous-1)>.020)
      this.base = hz
    this.previous = hz
    this.base += .00017*(hz-this.base)
    const amount = clamp((Math.abs(hz/this.base-1)-.009)*51,0,1)
    const pressure = amount*amount*(3-2*amount)
    const rate = pressure>this.motion ? .0008 : .00023
    this.motion += (pressure-this.motion)*(settling ? .003 : rate)
    const speed = this.motion>this.spread ? 7 : 2.3
    this.spread += (this.motion-this.spread)*(settling ? .003 : speed/(string.length*RATE))
  }
  tick(x, string, age, wait, knobs) {
    this.track(string,age)
    this.depth += .004*((knobs.depth ?? voices.Cavity.depth)/100-this.depth)
    this.contact += .004*((knobs.contact ?? voices.Cavity.contact)/100-this.contact)
    const move = this.depth*this.motion, spread = this.depth*this.spread
    const width = .90-.42*move
    const body = this.body.tick(x,string.pitch,width)
    const rich = Math.tanh(4.2*x+.56)-Math.tanh(.56)
    const part = this.upper.tick(rich,string.pitch*(2.02+.97*spread),.22+.22*spread)

    // During the bend, disperse the string through short allpasses. Use
    // alternating signs for the sides and quench them with the string.
    let sample = this.motion*(.23*body+.95*part)
    let ripple = 0, side = 0
    for (const line of this.lines) {
      const delayed = line.samples[line.pos]+.45*sample
      line.samples[line.pos] = sample-.45*delayed
      line.pos = (line.pos+1)%line.samples.length
      sample = delayed
      ripple += sample
      side = sample-side
    }
    this.amp += .006*(Math.abs(x)-this.amp)
    const wet = this.depth*Math.min(1,60*this.amp)
    // Fade the previous note over the last few ms of lookahead.
    const fade = wait ? Math.min(1,wait/220) : 1
    const swell = 1.95*(1-Math.exp(-age/.030))*fade
    const mid = (.16+.068*move+.09*spread)*body + (.10-.07*move)*(x-body) +
                .10*wet*ripple + .12*move*part
    this.side = swell*(.082*spread*width*this.body.low+.085*wet*side)
    this.dc += .004*(mid-this.dc)
    // Open the string's own attack. The detail outside the body band
    // recedes faster than the body. Keep both out of the bend filter states.
    const u = Math.max(0,1-age/.072)
    const pick = this.contact*(1-Math.exp(-age/.003))*u*u*fade
    return swell*(mid-this.dc) + 1.95*pick*(.084*x + .14*u*u*(x-body))
  }
}

// The other motion choices use a puff of air entering a changing cavity.
class Cavity {
  constructor() {
    this.band = new Band()
    this.fingers = new BendVoice()
    this.delay = new Float64Array(Math.round(.024*RATE))
    this.head = this.wait = this.last = this.side = this.midDC = this.sideDC = 0
    this.age = 1
    this.center = 900
    this.sweep = this.follow = null
  }
  tick(input, picked, string, knobs) {
    // Keep the previous note moving while we collect one analysis window.
    // Even an ambiguous pick gets a cavity, tuned to a neutral frequency.
    if (this.wait && --this.wait===0) {
      const hz = string.estimateHz()
      this.center = hz ? clamp(2*hz,410,1800) : 900
      this.age = 0
    }
    if (picked) this.wait = this.delay.length
    const x = this.delay[this.head]
    this.delay[this.head] = input
    this.head = (this.head+1)%this.delay.length
    const edge = Math.abs(x-this.last)
    this.last = x

    const open = 1-Math.exp(-1.8*this.age/string.length)
    const player = Number(knobs.depth!==undefined)
    this.follow ??= player
    this.follow += clamp(player-this.follow,-.004,.004)
    const fingers = this.fingers.tick(x,string,this.age,this.wait,knobs)

    // The short movement at contact and slow reopening have separate clocks.
    // Still holds the center steady while retaining the change in damping.
    this.sweep ??= knobs.sweep ?? 0
    this.sweep += .004*((knobs.sweep ?? this.sweep)-this.sweep)
    const contact = Math.exp(-this.age/.013)
    const hz = this.center*(1-.32*this.sweep*contact+.44*Math.abs(this.sweep)*open)
    const width = .032+.67*(1-contact)**3+.25*open
    const puff = 1.2*(knobs.puff ?? 0)*Math.exp(-this.age/.00065)*Math.tanh(19*edge)
    const pressure = Math.tanh(1.6*x+.22)-Math.tanh(.22)
    const y = this.band.tick(puff+(1-.30*contact)*pressure,hz,width)
    this.age += 1/RATE

    // Take both stereo components from the same two filter states.
    const low = width*this.band.low
    const mid = y+.98*low
    this.midDC += .004*(mid-this.midDC)
    this.sideDC += .004*(low-this.sideDC)
    this.side = this.follow*this.fingers.side + (1-this.follow)*.075*open*(low-this.sideDC)
    return this.follow*fingers + (1-this.follow)*.32*(mid-this.midDC)
  }
}

// The three sustained voices share the string analysis and crossfade in place.
class StringVoices {
  constructor() {
    this.crystal = new Crystal()
    this.cavity = new Cavity()
    this.crystalMix = this.cavityMix = null
    this.core = new Band()
    this.rim = new Band()
    this.scoop = new Scoop()
    this.history = new Float64Array(192)
    this.frame = new Float64Array(192)
    this.score = new Float64Array(107)
    this.pos = this.n = this.sum = this.motion = this.moving = 0
    this.pitch = this.target = this.anchor = 400
    this.age = this.press = this.side = 0
    this.midDC = this.sideDC = 0
    this.length = 1.2
  }
  estimateHz() {
    for (let i=0; i<this.frame.length; i++)
      this.frame[i] = this.history[(this.pos+i)%this.history.length]
    return fundamental(this.frame,this.score)
  }
  track(x) {
    this.sum += x
    if (++this.n < 6) return
    this.n = 0
    this.history[this.pos] = this.sum
    this.sum = 0
    this.pos = (this.pos+1) % this.history.length
    if (this.pos%48) return
    const hz = this.estimateHz()
    if (hz && this.press>.002) {
      // Large jumps can mean a new string or a change in the strongest
      // partial. Only local pitch movement opens the filter like a bend.
      const jump = Math.abs(Math.log2(hz/this.target))
      if (jump>.13) this.anchor = hz
      this.crystal.tune(hz,jump,this.age)
      this.target = hz
    }
    this.anchor += .071*(this.target-this.anchor)
    this.moving = clamp(Math.abs(Math.log2(this.target/this.anchor))*10,0,1)
  }
  tick(input, level, picked, knobs) {
    this.track(input)
    if (picked) {
      this.age = 0
      this.scoop.speed = ((knobs.scoop ?? 0)/100)*.31
    }
    this.pitch += .003*(this.target-this.pitch)
    this.motion += .001*(this.moving-this.motion)
    this.length += .001*(knobs.spread-this.length)
    this.age += 1/RATE
    const t = this.age/this.length
    const open = 1-Math.exp(-1.8*t)
    // A fast rise at contact flows into a slower widening sweep. A bend
    // brings that movement forward without restarting the attack.
    const hit = Math.exp(-this.age/.026)
    const reach = open + .21*this.motion
    const center = 1.20 + 2.10*reach + 1.08*hit
    this.press += .002*(level-this.press)
    const gain = .93/Math.sqrt(.022 + this.press)
    const x = input*gain
    const glass = Number(knobs.bend!==undefined)
    const mouth = Number(knobs.sweep!==undefined || knobs.depth!==undefined)
    this.crystalMix ??= glass
    this.cavityMix ??= mouth
    this.crystalMix += clamp(glass-this.crystalMix,-.004,.004)
    this.cavityMix += clamp(mouth-this.cavityMix,-.004,.004)
    const spreadMix = 1-this.crystalMix-this.cavityMix
    const crystal = this.crystal.tick(x,this,open,glass ? knobs : voices.Crystal,this.crystalMix>0)
    const cavity = this.cavity.tick(x,picked,this,mouth ? knobs : voices.Cavity)
    const core = this.core.tick(x, this.pitch, .62)
    // Smooth asymmetric compression supplies harmonics even near a pure
    // fundamental. The moving band selects different parts of that spectrum.
    const rich = Math.tanh(2.4*x + .53) - Math.tanh(.53)
    const width = .15+.26*open
    const rim = this.rim.tick(rich, this.pitch*center, width)
    // The two phases of the same filtered vibration yield its octave.
    // It rises with the pick, folds into the note and opens out again.
    const q = .62*this.core.low
    const octave = (core*core - q*q)/(.18+Math.sqrt(core*core + q*q))
    const body = (.35+.08*hit)*core + (.13+.25*reach)*rim + (1.75*hit+.24*open)*octave
    const side = .23*open*width*this.rim.low
    // Asymmetric shaping and the octave calculation also make a slowly
    // varying offset. Keep it out of both the center and the stereo image.
    this.midDC += .004*(body-this.midDC)
    this.sideDC += .004*(side-this.sideDC)
    const y = this.scoop.tick(body-this.midDC,side-this.sideDC)
    this.side = this.cavityMix*this.cavity.side + this.crystalMix*this.crystal.side + spreadMix*this.scoop.width
    return this.cavityMix*cavity + this.crystalMix*crystal + spreadMix*y
  }
}
const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x))

// Estimate a period directly from 24 ms of guitar averaged down to 8 kHz.
// The first strong maximum favours a fundamental over its subharmonics.
// Interpolate between lags, without rounding the result to a musical note.
function fundamental(wave, score) {
  let mean = 0
  for (let i=0; i<wave.length; i++) mean += wave[i]/wave.length
  for (let i=0; i<wave.length; i++) wave[i] -= mean
  let best = 0
  for (let lag=5; lag<score.length; lag++) {
    let cross = 0, power = 0
    for (let i=lag; i<wave.length; i++) {
      const a = wave[i], b = wave[i-lag]
      cross += 2*a*b
      power += a*a + b*b
    }
    score[lag] = cross/(power+1e-15)
    if (lag>=7 && score[lag-1]>score[lag] && score[lag-1]>=score[lag-2])
      best = Math.max(best,score[lag-1])
  }
  for (let lag=6; lag<score.length-1; lag++) {
    const a = score[lag-1], b = score[lag], c = score[lag+1]
    if (b >= Math.max(.75,.88*best) && b >= a && b > c)
      return 8000/(lag + .5*(a-c)/(a-2*b+c))
  }
  return 0
}

// A rotating, damped resonator driven by a short pressure pulse. The radius
// determines pitch and decay. See van den Doel, "Physically based models for
// liquid sounds", equations 5 and 6. Use a modest rise per decay time.
class Bubble {
  constructor() {
    this.active = false
  }
  excite(frequency, rise, force, delay, drive, lock) {
    this.active = true
    this.age = -Math.round(delay * RATE)
    const damping = (.043 + .0014 * Math.sqrt(frequency)) * frequency * (lock || 1)
    // Four overlapping strikes fit in the voice pool. Fade long low modes
    // before their slots are reused, even under the fastest re-attacks.
    this.life = Math.min(Math.floor(.30*RATE), Math.ceil(9 * RATE / damping))
    this.loss = Math.exp(-damping / RATE)
    this.target = 2 * Math.PI * frequency / RATE
    this.angle = this.target
    this.glide = lock ? clamp(10*RATE/frequency, 290, 1040) : 0
    this.bend = 1.8*rise
    this.step = this.angle * rise * damping / RATE
    this.x = this.y = 0
    // Compress the measured distribution of pick pressure into the first
    // third-cycle. Its shape, along with its energy, affects the excitation.
    this.pressure = drive
    this.width = Math.max(3, Math.round(.33 * RATE / frequency))
    this.force = force
  }
  tick() {
    if (!this.active) return 0
    const t = this.age++
    if (t < 0) return 0
    if (t >= this.life) this.active = false
    // A tuned plink approaches its target from below, then stays there.
    if (this.glide) this.angle = this.target*(1-this.bend*Math.max(0,1-t/this.glide)**2)
    if (t < this.width) {
      const i = Math.floor(t * this.pressure.length / this.width)
      const j = Math.floor((t+1) * this.pressure.length / this.width)
      this.x += this.force * (this.pressure[j-1] - (i ? this.pressure[i-1] : 0))
    }
    const c = this.loss * Math.cos(this.angle), s = this.loss * Math.sin(this.angle)
    if (!this.glide) this.angle += this.step
    const x = c*this.x - s*this.y
    this.y = s*this.x + c*this.y
    this.x = x
    return this.y * Math.min(1,(this.life-t)/1440)
  }
}

// Short early reflections followed by a damped, orthogonal feedback network.
class Space {
  constructor() {
    this.lines = [1409, 1789, 2081, 2477, 2777, 3089, 3461, 3877].map(n => new Float32Array(n))
    this.returns = new Float64Array(8)
    this.index = new Uint32Array(8)
    this.early = new Float32Array(2048)
    this.i = 0
  }
  tick(x) {
    const e = this.early, k = this.i, y = this.returns
    e[k] = x
    this.i = (k+1) & 2047
    const a = .32*e[(k-313)&2047] - .22*e[(k-875)&2047] + .17*e[(k-1549)&2047]
    const b = .29*e[(k-487)&2047] - .20*e[(k-733)&2047] + .18*e[(k-1811)&2047]
    let sum = 0
    for (let i=0; i<8; i++) {
      y[i] += .38 * (this.lines[i][this.index[i]] - y[i])
      sum += y[i]
    }
    const feedback = .69
    for (let i=0; i<8; i++) {
      const buf = this.lines[i], p = this.index[i]
      buf[p] = .32 * (x + (i%2 ? a : b)) + feedback * (.25*sum - y[i])
      this.index[i] = (p+1) % buf.length
    }
    this.left = a + y[0] - y[2] + y[5] + y[7]
    this.right = b + y[1] + y[3] - y[4] + y[6]
  }
}

class Water {
  constructor() {
    this.room = new Space()
    this.flow = new StringVoices()
    this.blend = null
    this.bubbles = Array.from({length:12}, () => new Bubble())
    this.next = 0
    this.low = this.body = this.air = this.attack = this.level = 0
    this.edge = this.bed = this.wait = this.splash = this.bloom = 0
    this.mix = this.bypass = this.space = this.trim = 0
    this.count = this.dip = this.dipHigh = 0
    this.pressure = new Float32Array(576)
    this.wave = new Float64Array(192)
    this.score = new Float64Array(107)
  }
  strike() {
    const size = this.size
    const n = this.pressure.length
    const rms = Math.sqrt(this.power/n)
    if (rms < .003) return
    // A moment of the spectrum, continuous even between notes of a chord.
    const color = clamp(Math.sqrt(this.change/(this.mass+1e-12))*RATE/(2*Math.PI), 145, 1700)
    const push = clamp(this.moment/(this.total*n), .18, .82)
    const level = Math.tanh(1.14 * (rms/.078)**.68)
    const pitch = 660 * (color/570)**.6 * (.06/rms)**.28 * (1 + 1.45*(push-.5))
    const played = this.lock && fundamental(this.wave, this.score)
    const frequency = played ? played * 2**(2-2*size) : clamp(pitch * 2**(1.85*(.5-size)),295,2550)
    const rise = .089 + .086*push
    const curve = this.pressure
    for (let i=0; i<n; i++) curve[i] /= this.total
    // All pressure pulses finish before another pick can reuse the buffer.
    const bubble = (freq, slope, gain, delay, lock=0) => {
      this.bubbles[this.next].excite(Math.min(freq,8200), slope, level*gain, delay, curve, lock)
      this.next = (this.next+1) % this.bubbles.length
    }
    bubble(frequency, rise, .82, .005*push, played ? this.lock : 0)
    bubble(frequency*(2.19 + push), .058, .10 + .25*level, 0)
    bubble(frequency*(1.12 + .92*push), .080, .31*push, .008 + .014*push)
    this.bloom = level
    this.level = Math.max(this.level, rms)
    this.bed = Math.max(this.bed, this.edge)
  }
  process(input, left, right, knobs) {
    const trim = 10**((knobs.gain || 0)/20)
    const spreading = !!knobs.spread
    if (this.blend===null) this.blend = Number(spreading)
    const strings = (knobs.strings || 0)/100, space = (knobs.space || 0)/100
    for (let i=0; i<left.length; i++) {
      this.trim += .01*(trim - this.trim)
      this.mix += .004*(strings - this.mix)
      this.space += .004*(space - this.space)
      this.bypass += .004*(Number(!!knobs.dry) - this.bypass)
      const x = clamp((input[i] || 0)*this.trim, -1, 1)
      const diff = .19*(x - this.low)
      this.low += diff
      this.body += .052*(this.low - this.body)
      const high = x - this.low
      const p = Math.abs(x), h = Math.abs(high)
      // Fast and slow followers in two bands catch both a muted pick and
      // a new string picked over one that is still vibrating.
      this.attack += .012*(p - this.attack)
      this.level += .00093*(p - this.level)
      this.edge += .016*(h - this.edge)
      this.bed += .00089*(h - this.bed)
      // When the pick briefly damps a ringing string, even a quieter
      // re-attack can stand out against the last few milliseconds.
      this.dip += .005*(this.attack - this.dip)
      this.dipHigh += .005*(this.edge - this.dipHigh)
      const picked = this.edge > .22*this.attack && this.edge > .0014 + 1.53*this.dipHigh &&
                     this.attack > .005 + 1.34*this.dip
      const onset = !this.wait &&
        (this.attack > .011 + 1.95*this.level || this.edge > .0036 + 2.19*this.bed || picked)
      if (this.wait) this.wait--
      if (onset) {
        this.wait = 3800
        this.size = (knobs.size ?? 50)/100
        this.lock = knobs.lock
        this.count = spreading ? 0 : this.lock ? this.wave.length*6 : this.pressure.length
        this.at = 0
        this.wave.fill(0)
        this.total = this.mass = this.power = this.change = this.moment = 0
        this.splash = 1
      }
      if (this.count) {
        const k = this.at++
        if (this.lock) this.wave[Math.floor(k/6)] += this.low
        if (k < this.pressure.length) {
          this.mass += this.low*this.low
          this.power += x*x
          this.change += diff*diff
          const force = p + 2*h
          this.total += force
          this.moment += force*k
          this.pressure[k] = this.total
        }
        if (!--this.count) this.strike()
      }
      let plink = 0
      for (let j=0; j<this.bubbles.length; j++) plink += this.bubbles[j].tick()
      // Keep direct pick texture at impact. Let the actual string bloom
      // behind the drop so a bend, a slide and a mute still come through.
      const contact = this.splash * (.80*this.body + 1.85*high)
      this.splash *= .9961
      this.bloom *= .99986
      this.air += (.043 + .17*this.bloom)*(this.low - this.air)
      const sustain = Math.tanh(4.5*(this.air + .65*(this.air - this.body)))
      const wet = plink*(1-.45*this.mix) + contact + .56*this.mix*sustain*(1-this.splash)
      this.blend += .006*(Number(spreading)-this.blend)
      const flow = this.flow.tick(this.low, this.level, onset, spreading ? knobs : voices.Spread)
      const direct = .93*Math.tanh(1.35*(this.blend*flow + (1-this.blend)*wet))
      const side = this.blend*(1-this.bypass)*this.flow.side
      this.room.tick(direct)
      const main = this.bypass*x + (1-this.bypass)*direct
      const send = (1-this.bypass)*this.space
      left[i] = clamp(main + side + send*this.room.left, -1, 1)
      right[i] = clamp(main - side + send*this.room.right, -1, 1)
    }
  }
}

// Render the same effect locally without opening an audio device.
function renderWav(input, knobs) {
  const frames = input.length + Math.round(RATE*(.6 + 1.8*(knobs.space || 0)/100))
  const left = new Float32Array(frames), right = new Float32Array(frames)
  new Water().process(input, left, right, knobs)
  const wav = new DataView(new ArrayBuffer(44 + frames*6))
  function label(offset, text) {
    for (let i=0; i<text.length; i++) wav.setUint8(offset+i, text.charCodeAt(i))
  }
  label(0, 'RIFF')
  wav.setUint32(4, 36 + frames*6, true)
  label(8, 'WAVEfmt ')
  wav.setUint32(16, 16, true)
  wav.setUint16(20, 1, true)
  wav.setUint16(22, 2, true)
  wav.setUint32(24, RATE, true)
  wav.setUint32(28, RATE*6, true)
  wav.setUint16(32, 6, true)
  wav.setUint16(34, 24, true)
  label(36, 'data')
  wav.setUint32(40, frames*6, true)
  let pos = 44
  for (let i=0; i<frames; i++) {
    for (const v of [left[i], right[i]]) {
      const sample = Math.round(v*8388607)
      wav.setUint8(pos++, sample)
      wav.setUint8(pos++, sample >> 8)
      wav.setUint8(pos++, sample >> 16)
    }
  }
  return wav.buffer
}

if (typeof AudioWorkletProcessor !== 'undefined') {
  registerProcessor('water', class extends AudioWorkletProcessor {
    constructor(options) {
      super()
      this.water = new Water()
      this.knobs = options.processorOptions
      this.port.onmessage = e => { this.knobs = e.data }
      this.frames = this.peak = this.level = 0
    }
    process(inputs, outputs) {
      const [left, right] = outputs[0]
      const input = inputs[0][0]
      if (!input) return true
      this.water.process(input, left, right, this.knobs)
      for (let i=0; i<input.length; i++) {
        this.peak = Math.max(this.peak, Math.abs(left[i]), Math.abs(right[i]))
        this.level = Math.max(this.level, Math.abs(input[i]))
      }
      this.frames += left.length
      if (this.frames >= RATE/40) {
        this.port.postMessage([this.peak, this.level])
        this.frames = this.peak = this.level = 0
      }
      return true
    }
  })
}
