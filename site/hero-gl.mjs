// The hero's connectome, alive: the still picture drawn through a small WebGL shader that keeps it moving without
// ever repeating itself exactly. Illustrative only: nothing here reads or stands for any system state.
//
//   breathing   a slow zoom and drift on incommensurate periods (no two minutes look alike)
//   flow        a faint liquid warp from layered noise, so the strands seem to sway
//   twinkle     bright nodes flicker on their own noise clock
//   signals     a band of light sweeps across the network; each sweep picks its own angle, speed and width
//   bursts      a node fires and its light ripples outward along the strands nearby, at random bright points
//   attention   the network brightens softly where the pointer is, and the whole picture leans toward it
//
// Light is added only where the picture already has structure (multiplied by its own brightness), so the dark
// ground stays dark and the image stays grayscale. Paused while off screen or hidden; not started with reduced
// motion, without WebGL, or when WebGL is drawn in software on the processor (no GPU: SwiftShader, llvmpipe), where
// the shader would cost every frame tens of milliseconds of CPU (measured: docs/site/VALIDATION.md). The page then
// shows the still picture, with a CSS drift when motion is allowed. `?gl=software` in the address runs the shader
// anyway (the browser tests use it).

const VERT = `attribute vec2 p; varying vec2 v; void main(){ v = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }`;

const FRAG = `precision mediump float;
varying vec2 v;
uniform sampler2D img;
uniform vec2 res;        // canvas pixels
uniform vec2 imgSize;    // picture pixels
uniform float t;
uniform vec2 ptr;        // pointer in uv, or (-9,-9)
uniform float ptrOn;     // 0..1, eased
uniform vec4 sweep;      // dir.x, dir.y, phase 0..1, width
uniform vec4 burst[4];   // uv.x, uv.y, age seconds, strength

float h(vec2 q){ return fract(sin(dot(q, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 q){ vec2 i = floor(q), f = fract(q); f = f * f * (3. - 2. * f);
  return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
float fbm(vec2 q){ float a = .5, s = 0.; for (int k = 0; k < 4; k++) { s += a * n(q); q *= 2.03; a *= .5; } return s; }

void main(){
  // object-fit: cover, focused a little right of centre where the brain is
  float ca = res.x / res.y, ia = imgSize.x / imgSize.y;
  vec2 uv = v; uv.y = 1. - uv.y;
  vec2 sc = ca > ia ? vec2(1., ia / ca) : vec2(ca / ia, 1.);
  vec2 focus = ca < 1. ? vec2(.52, .42) : vec2(.55, .40);   // the CSS object-position, portrait and landscape
  uv = (uv - .5) * sc + mix(vec2(.5), focus, 1. - sc);

  // breathing and drift, on periods that do not divide one another
  float z = 1. + .018 * sin(t * .21) + .010 * sin(t * .067 + 1.3);
  vec2 drift = vec2(.007 * sin(t * .053) + .004 * sin(t * .131 + 2.), .005 * cos(t * .047) + .003 * sin(t * .113));
  vec2 lean = (ptr - .5) * .012 * ptrOn;
  uv = (uv - focus) / z + focus + drift + lean;

  // flow: a faint warp that moves like something suspended in liquid
  vec2 w = vec2(fbm(uv * 3.1 + vec2(t * .045, -t * .031)), fbm(uv * 3.1 + vec2(-t * .038, t * .052) + 7.3)) - .5;
  uv += w * .0042;

  vec3 c = texture2D(img, uv).rgb;
  float L = dot(c, vec3(.299, .587, .114));
  float lit = smoothstep(.16, .85, L);          // where there is structure to light

  // twinkle: bright nodes flicker on their own clock
  float tw = n(uv * 140. + t * 1.7) * n(uv * 61. - t * .9);
  float node = smoothstep(.55, .95, L);
  float add = node * tw * .55;

  // a signal sweeping across the network
  vec2 d = normalize(sweep.xy);
  float along = dot(uv - .5, d) + .6;          // 0..1.2 across the picture
  float band = exp(-pow((along - sweep.z * 1.4 + .1) / sweep.w, 2.));
  add += band * lit * (.55 + .45 * n(uv * 40. + t));

  // bursts: a node fires and the light runs outward along nearby strands
  for (int i = 0; i < 4; i++) {
    vec4 b = burst[i];
    if (b.w > 0.) {
      float r = length((uv - b.xy) * vec2(ia, 1.));
      float front = b.z * .16;                   // ripple radius grows with age
      float ring = exp(-pow((r - front) / .035, 2.)) * exp(-b.z * .9);
      float core = exp(-r * r / .0009) * exp(-b.z * 2.4);
      add += b.w * (ring * lit * 1.3 + core * 1.6);
    }
  }

  // attention: the strands brighten softly near the pointer
  float pr = length((uv - ptr) * vec2(ia, 1.));
  add += ptrOn * lit * .45 * exp(-pr * pr / .02);

  c += vec3(add) * (.6 + .4 * L);
  gl_FragColor = vec4(c, 1.);
}`;

function compile(gl, type, src) {
  const s = gl.createShader(type);
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) || 'shader');
  return s;
}

// Bright points of the picture, where bursts may start: read once from a small copy.
function brightPoints(image) {
  const W = 96, H = 54, cv = document.createElement('canvas');
  cv.width = W; cv.height = H;
  const cx = cv.getContext('2d', { willReadFrequently: true });
  cx.drawImage(image, 0, 0, W, H);
  const px = cx.getImageData(0, 0, W, H).data, out = [];
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (px[(y * W + x) * 4] > 150) out.push([(x + .5) / W, (y + .5) / H]);
  return out.length ? out : [[.5, .45]];
}

// True when the context is drawn by a software rasteriser rather than a GPU (unknown counts as a GPU).
function softwareGl(gl) {
  const info = gl.getExtension('WEBGL_debug_renderer_info');
  const name = String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER) || '');
  return /swiftshader|llvmpipe|softpipe|software|basic render/i.test(name);
}

export function startHero(section) {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const img = section.querySelector('#hero-img');
  if (reduce.matches) { section.classList.add('gl-still'); return null; }
  const canvas = document.createElement('canvas');
  canvas.className = 'hero-gl';
  canvas.setAttribute('aria-hidden', 'true');
  const gl = canvas.getContext('webgl', { alpha: false, antialias: false, powerPreference: 'low-power', preserveDrawingBuffer: false });
  if (!gl || (softwareGl(gl) && new URLSearchParams(location.search).get('gl') !== 'software')) {
    section.classList.add('gl-off');
    return null;
  }

  let prog;
  try {
    prog = gl.createProgram();
    gl.attachShader(prog, compile(gl, gl.VERTEX_SHADER, VERT));
    gl.attachShader(prog, compile(gl, gl.FRAGMENT_SHADER, FRAG));
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error('link');
  } catch { section.classList.add('gl-off'); return null; }
  gl.useProgram(prog);
  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, 'p');
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const U = (name) => gl.getUniformLocation(prog, name);
  const u = { res: U('res'), imgSize: U('imgSize'), t: U('t'), ptr: U('ptr'), ptrOn: U('ptrOn'), sweep: U('sweep'), burst: U('burst') };

  const state = { raf: 0, visible: true, onscreen: true, t0: performance.now(), ptr: [-9, -9], ptrOn: 0, ptrWant: 0,
    sweep: null, bursts: [], nextBurst: 1.5, points: null, ready: false, frames: 0 };

  const newSweep = (now) => {
    const a = Math.random() * Math.PI * 2;
    // mostly with the picture's own streams (left to right), sometimes across them
    const ang = Math.random() < .6 ? (Math.random() - .5) * .9 : a;
    state.sweep = { dx: Math.cos(ang), dy: Math.sin(ang), start: now, dur: 4.5 + Math.random() * 5, width: .06 + Math.random() * .09,
      rest: 1.5 + Math.random() * 4 };
  };

  const upload = () => {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
    gl.uniform2f(u.imgSize, img.naturalWidth, img.naturalHeight);
    state.points = brightPoints(img);
    state.ready = true;
    section.querySelector('.hero-media').after(canvas);
    resize();
    requestAnimationFrame(() => section.classList.add('gl-on'));
    loop();
  };

  function resize() {
    const dpr = Math.min(devicePixelRatio || 1, 1.5), r = canvas.getBoundingClientRect();
    const w = Math.max(1, Math.round(r.width * dpr)), hgt = Math.max(1, Math.round(r.height * dpr));
    if (canvas.width !== w || canvas.height !== hgt) { canvas.width = w; canvas.height = hgt; }
    gl.viewport(0, 0, w, hgt);
    gl.uniform2f(u.res, w, hgt);
  }

  function frame(ms) {
    state.raf = 0;
    if (!(state.visible && state.onscreen)) return;
    const now = (ms - state.t0) / 1000;
    // the pointer's attention fades in and out
    state.ptrOn += (state.ptrWant - state.ptrOn) * .04;
    if (!state.sweep) newSweep(now);
    const sw = state.sweep, ph = (now - sw.start) / sw.dur;
    if (ph > 1 + sw.rest / sw.dur) newSweep(now);
    // bursts at random bright points, at irregular intervals, at most four alive
    if (now > state.nextBurst) {
      const p = state.points[Math.floor(Math.random() * state.points.length)];
      state.bursts.push({ x: p[0], y: p[1], born: now, s: .55 + Math.random() * .6 });
      if (state.bursts.length > 4) state.bursts.shift();
      state.nextBurst = now + .8 + Math.random() * 2.6 + (Math.random() < .2 ? 3 : 0);
    }
    const arr = new Float32Array(16);
    state.bursts.forEach((b, i) => { arr.set([b.x, b.y, now - b.born, (now - b.born) < 6 ? b.s : 0], i * 4); });
    gl.uniform1f(u.t, now);
    gl.uniform2f(u.ptr, state.ptr[0], state.ptr[1]);
    gl.uniform1f(u.ptrOn, state.ptrOn);
    gl.uniform4f(u.sweep, sw.dx, sw.dy, Math.min(Math.max(ph, 0), 1.2), sw.width);
    gl.uniform4fv(u.burst, arr);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    state.frames++;
    loop();
  }
  function loop() { if (!state.raf && state.ready && state.visible && state.onscreen) state.raf = requestAnimationFrame(frame); }

  new IntersectionObserver((es) => { for (const e of es) state.onscreen = e.isIntersecting; loop(); }).observe(section);
  document.addEventListener('visibilitychange', () => { state.visible = !document.hidden; loop(); });
  new ResizeObserver(() => { if (state.ready) resize(); }).observe(canvas);
  section.addEventListener('pointermove', (e) => {
    const r = canvas.getBoundingClientRect(), ca = r.width / r.height, ia = img.naturalWidth / img.naturalHeight || 16 / 9;
    // the same cover mapping as the shader, without breathing
    const sc = ca > ia ? [1, ia / ca] : [ca / ia, 1];
    const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
    const f = ca < 1 ? [.52, .42] : [.55, .40];
    state.ptr = [(x - .5) * sc[0] + .5 + (f[0] - .5) * (1 - sc[0]), (y - .5) * sc[1] + .5 + (f[1] - .5) * (1 - sc[1])];
    state.ptrWant = e.pointerType === 'mouse' ? 1 : .6;
  }, { passive: true });
  section.addEventListener('pointerleave', () => { state.ptrWant = 0; });
  canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); state.ready = false; section.classList.remove('gl-on'); section.classList.add('gl-off'); });
  reduce.addEventListener?.('change', () => { if (reduce.matches) { state.ready = false; section.classList.remove('gl-on'); section.classList.add('gl-still'); } });

  if (img.complete && img.naturalWidth) upload(); else img.addEventListener('load', upload, { once: true });
  return { state };
}
