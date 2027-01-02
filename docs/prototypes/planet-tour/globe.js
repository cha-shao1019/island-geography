// 蓋婭・地理星球的 3D 引擎（命令式）。React 只透過 createGlobe 回傳的 API 操作。
// 光照依序疊：1 地形起伏 → 2 顏色 → 3 程序化細部 → 4 材質（海面菲涅耳、太陽反光）→ 5 雲影 → 6 大氣、晨昏線、夜燈。
// 自訂 ShaderMaterial 輸出線性色彩，由 OutputPass 統一做 ACES 色調映射與 sRGB 轉換。
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';

/** 經緯度 → 單位球上的方向（和 SphereGeometry 的貼圖座標一致） */
export function dirOf(lon, lat) {
  const a = ((lon + 180) / 360) * Math.PI * 2, p = (lat * Math.PI) / 180;
  return new THREE.Vector3(-Math.cos(a) * Math.cos(p), Math.sin(p), Math.sin(a) * Math.cos(p));
}
/** 單位球上的方向 → 經緯度 */
export function lonLatOf(v) {
  const n = v.clone().normalize();
  let a = Math.atan2(n.z, -n.x);
  if (a < 0) a += Math.PI * 2;
  return [(a / (Math.PI * 2)) * 360 - 180, (Math.asin(THREE.MathUtils.clamp(n.y, -1, 1)) * 180) / Math.PI];
}

const NOISE = `float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float noise(vec2 p){vec2 i=floor(p),f=fract(p);vec2 u=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),u.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),u.x),u.y);}
float fbm(vec2 p){float v=0.,a=.5;mat2 r=mat2(.8,-.6,.6,.8);for(int i=0;i<4;i++){v+=a*noise(p);p=r*p*2.03+11.;a*=.5;}return v;}`;

const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

export function createGlobe({ container, pinLayer, lite = false, reduceMotion = false, onPick, onPin, onReady, onError }) {
  const W = () => container.clientWidth || window.innerWidth, H = () => container.clientHeight || window.innerHeight;
  const R = new THREE.WebGLRenderer({ antialias: !lite, powerPreference: 'high-performance' });
  R.setPixelRatio(lite ? 1 : Math.min(window.devicePixelRatio || 1, 1.5));
  R.setSize(W(), H());
  R.toneMapping = THREE.ACESFilmicToneMapping;
  R.toneMappingExposure = 0.95;
  R.outputColorSpace = THREE.SRGBColorSpace;
  container.appendChild(R.domElement);
  R.domElement.setAttribute('aria-label', '可以拖曳旋轉、捲動縮放的 3D 星球');

  const S = new THREE.Scene();
  const C = new THREE.PerspectiveCamera(32, W() / H(), 0.01, 200);
  C.position.copy(dirOf(62, 22).multiplyScalar(4.3));
  const ctl = new OrbitControls(C, R.domElement);
  Object.assign(ctl, { enablePan: false, enableDamping: true, dampingFactor: 0.08, minDistance: 1.32, maxDistance: 7, zoomSpeed: 0.7 });
  ctl.autoRotateSpeed = 0.35;

  const tag = lite ? '2k' : '4k';
  const L = new THREE.TextureLoader();
  const load = (f, srgb) => new Promise((ok, no) => L.load(`planet/${f}`, (t) => { if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = R.capabilities.getMaxAnisotropy() > 4 ? 8 : 1; ok(t); }, undefined, () => no(new Error(`貼圖載入失敗：${f}`))));

  const sun = new THREE.Vector3(1, 0, 0);
  const U = {
    uCol: { value: null }, uO: { value: null }, uH: { value: null }, uM: { value: null }, uC: { value: null }, uL: { value: null }, uK: { value: null },
    uSun: { value: sun }, uCloudU: { value: 0 }, uTexel: { value: 1 / (lite ? 2048 : 4096) }, uKop: { value: 0 }, uNight: { value: 0 },
  };
  const segs = lite ? [256, 128] : [640, 320];
  const planetMat = new THREE.ShaderMaterial({
    uniforms: U,
    vertexShader: `uniform sampler2D uH,uM;varying vec2 vUv;varying vec3 vW;
    void main(){vUv=uv;float h=texture2D(uH,uv).r*smoothstep(.35,.65,texture2D(uM,uv).r);vec3 p=position*(1.+h*.007);vec4 w=modelMatrix*vec4(p,1.);vW=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}`,
    fragmentShader: `uniform sampler2D uCol,uO,uH,uM,uC,uL,uK;uniform vec3 uSun;uniform float uCloudU,uTexel,uKop,uNight;varying vec2 vUv;varying vec3 vW;
    ${NOISE}
    void main(){
      vec3 N=normalize(vW);vec3 V=normalize(cameraPosition-vW);float camD=length(cameraPosition-vW);
      float e=uTexel;float h=texture2D(uH,vUv).r,hx=texture2D(uH,vUv+vec2(e,0)).r,hy=texture2D(uH,vUv+vec2(0,e*2.)).r;
      vec3 T=normalize(cross(vec3(0,1,0),N)+1e-4),B=normalize(cross(N,T));
      float land=smoothstep(.4,.6,texture2D(uM,vUv).r+(noise(vUv*vec2(9000.,4500.))-.5)*.12);
      vec2 dp=vUv*vec2(4096.,2048.);float dn=fbm(dp*.35)-.5;
      vec3 Nl=normalize(N+(T*(h-hx)+B*(hy-h))*-14.*(4096.*e)+(T*dn+B*(fbm(dp*.35+7.)-.5))*.06*smoothstep(3.2,1.6,camD));
      vec3 c=mix(texture2D(uO,vUv).rgb,texture2D(uCol,vUv).rgb,land);c=pow(c,vec3(2.2));
      c*=.88+.24*fbm(dp*.08)*land;
      vec3 k=pow(texture2D(uK,vUv).rgb,vec3(2.2));c=mix(c,k*1.15,uKop*land);
      float mu=dot(N,uSun);float day=smoothstep(-.18,.22,mu);
      vec3 n=mix(N,Nl,land*(1.-uKop*.6));
      float dif=max(dot(n,uSun)*.85+.15,0.)*smoothstep(-.1,.15,mu);
      dif=mix(dif,max(dif,.55*day),uKop);
      float sh=smoothstep(.32,.8,texture2D(uC,vUv+vec2(uCloudU+.0035,-.0018)).r)*(1.-uKop);
      vec3 sunCol=mix(vec3(1.,.55,.3),vec3(1.,.96,.9),smoothstep(0.,.35,mu));
      vec3 col=c*(sunCol*dif*2.15*(1.-sh*.38)+vec3(.20,.34,.6)*.2*day+.012);
      float wn=fbm(dp*.5)-.5;vec3 No=normalize(N+(T*wn+B*(fbm(dp*.5+3.)-.5))*.025);
      vec3 Rf=reflect(-V,No);float fr=.02+.98*pow(1.-max(dot(No,V),0.),5.);
      vec3 skyRef=mix(vec3(.25,.45,.8),vec3(.6,.75,1.),pow(1.-max(dot(No,V),0.),2.))*day;
      float glint=pow(max(dot(Rf,uSun),0.),420.)*1.4+pow(max(dot(Rf,uSun),0.),30.)*.06;
      col=mix(col,col*(1.-fr)+skyRef*fr*1.1+sunCol*glint*(1.-sh)*day,1.-land);
      float rim=pow(1.-max(dot(N,V),0.),2.6);
      col=mix(col,vec3(.35,.58,1.)*1.2*day,rim*.62*day);
      col+=vec3(.06,.1,.2)*pow(1.-max(dot(N,V),0.),3.)*smoothstep(.1,-.3,mu)*.9;
      float lights=texture2D(uL,vUv).r;float night=smoothstep(.06,-.2,mu);
      col+=c*vec3(.35,.45,.7)*.1*uNight*night; // 夜晚圖層：留一點月光，看得出大陸輪廓
      float dots=smoothstep(.58,.92,noise(dp*1.7))+smoothstep(.7,.95,noise(dp*4.1))*.6;
      col+=vec3(1.,.7,.36)*pow(lights,1.4)*(.15+dots*2.2)*night*1.6*(1.-sh*.6);
      gl_FragColor=vec4(col,1.);}`,
  });
  const planet = new THREE.Mesh(new THREE.SphereGeometry(1, segs[0], segs[1]), planetMat);
  S.add(planet);

  const cloudMat = new THREE.ShaderMaterial({
    uniforms: U, transparent: true, depthWrite: false,
    vertexShader: `varying vec2 vUv;varying vec3 vW;void main(){vUv=uv;vec4 w=modelMatrix*vec4(position,1.);vW=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}`,
    fragmentShader: `uniform sampler2D uC;uniform vec3 uSun;uniform float uCloudU,uKop;varying vec2 vUv;varying vec3 vW;
    ${NOISE}
    void main(){vec3 N=normalize(vW);vec3 V=normalize(cameraPosition-vW);
     vec2 uv=vUv+vec2(uCloudU,0.);vec2 dp=uv*vec2(2048.,1024.);float raw=texture2D(uC,uv).r+(fbm(dp*.25)-.5)*.16+(fbm(dp*1.1)-.5)*.14;
     float c=smoothstep(.3,.86,raw);float mu=dot(N,uSun);float lit=smoothstep(-.15,.25,mu);float thick=smoothstep(.5,1.,raw);
     vec3 sunCol=mix(vec3(1.,.6,.38),vec3(1.,.98,.95),smoothstep(0.,.35,mu));
     vec3 col=sunCol*(max(mu,0.)*1.45+.1)*(1.-thick*.3)+vec3(.25,.35,.55)*.12;
     col+=sunCol*pow(1.-max(dot(N,V),0.),3.)*.5*lit;
     float camD=length(cameraPosition);float fade=smoothstep(1.25,1.9,camD); // 拉得很近時雲變淡，才看得到地面
     gl_FragColor=vec4(col*lit,c*.9*(.15+.85*lit)*fade*(1.-uKop*.85));}`,
  });
  const clouds = new THREE.Mesh(new THREE.SphereGeometry(1.014, segs[0] / 2, segs[1] / 2), cloudMat);
  S.add(clouds);

  const atm = new THREE.Mesh(new THREE.SphereGeometry(1.05, 160, 80), new THREE.ShaderMaterial({
    uniforms: U, transparent: true, side: THREE.BackSide, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: `varying vec3 vW;void main(){vec4 w=modelMatrix*vec4(position,1.);vW=w.xyz;gl_Position=projectionMatrix*viewMatrix*w;}`,
    fragmentShader: `uniform vec3 uSun;varying vec3 vW;void main(){
     vec3 rd=normalize(vW-cameraPosition);float t=-dot(cameraPosition,rd);vec3 pc=cameraPosition+rd*t;
     float b=length(pc);if(b<1.||t<0.)discard; // 擋在星球後面的部分不畫，光暈和星球邊緣之間不會有縫
     float halo=exp(-(b-1.)/.013)*.9+exp(-(b-1.)/.004)*.6;
     vec3 Np=normalize(pc);float mu=dot(Np,uSun);float lit=smoothstep(-.12,.3,mu);
     vec3 c=mix(vec3(1.,.58,.34),vec3(.34,.6,1.),smoothstep(-.04,.2,mu));
     float fwd=pow(max(dot(rd,uSun),0.),8.)*.7;
     gl_FragColor=vec4(c*halo*(lit*1.25+fwd*lit),1.);}`,
  }));
  S.add(atm);

  const sg = new THREE.BufferGeometry(), sp = [], sc = [];
  for (let i = 0; i < 3500; i++) {
    const v = new THREE.Vector3().randomDirection().multiplyScalar(90); sp.push(v.x, v.y, v.z);
    const b = Math.pow(Math.random(), 3) * 0.9 + 0.1, t = Math.random(); sc.push(b * (t > 0.8 ? 1 : 0.8), b * 0.85, b * (t < 0.2 ? 1 : 0.9));
  }
  sg.setAttribute('position', new THREE.Float32BufferAttribute(sp, 3));
  sg.setAttribute('color', new THREE.Float32BufferAttribute(sc, 3));
  const stars = new THREE.Points(sg, new THREE.PointsMaterial({ size: 1.4, sizeAttenuation: false, vertexColors: true, transparent: true, depthWrite: false }));
  stars.renderOrder = -1;
  S.add(stars);

  const rt = new THREE.WebGLRenderTarget(W(), H(), { type: THREE.HalfFloatType, samples: lite ? 0 : 4 });
  const comp = new EffectComposer(R, rt);
  comp.setPixelRatio(R.getPixelRatio());
  comp.addPass(new RenderPass(S, C));
  const bloom = lite ? null : new UnrealBloomPass(new THREE.Vector2(W(), H()), 0.32, 0.5, 0.9);
  if (bloom) comp.addPass(bloom);
  comp.addPass(new OutputPass());

  /* ---------- 實驗圖層：雨帶（ITCZ）、副熱帶高壓、地面風 ---------- */
  const LU = { uDl: { value: 0 }, uDn: { value: 0 }, uSp: { value: 1 }, uT: { value: 0 }, uA: { value: 0 } };
  const labMesh = new THREE.Mesh(new THREE.SphereGeometry(1.019, 200, 100), new THREE.ShaderMaterial({
    uniforms: LU, transparent: true, depthWrite: false,
    vertexShader: 'varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: `uniform float uDl,uDn,uSp,uT,uA;varying vec2 vUv;${NOISE}
    float bump(float x,float a,float b){return smoothstep(a-14.,a+8.,x)*smoothstep(b+14.,b-8.,x);}
    float amp(float lo){return .3+.4*max(max(bump(lo,66.,128.),bump(lo,-8.,56.)*.85),bump(lo,-104.,-58.)*.72);}
    vec2 wind(float la,float ph){ // 地面風：往雨帶吹；副高以外轉成往極區吹，再加上自轉造成的偏向
      float mv;if(abs(uSp)<.5)mv=la>ph?-1.:1.;else{float s=.3*uDl;if(la>ph)mv=la<30.+s?-1.:(la<60.+s?1.:-1.);else mv=la>-30.+s?1.:(la>-60.+s?-1.:1.);}
      return normalize(vec2(uSp*mv*clamp(la/9.,-1.,1.)*1.15,mv));}
    void main(){float lo=vUv.x*360.-180.,la=vUv.y*180.-90.,ph=uDl*amp(lo);vec4 o=vec4(0.);
      float hi=.3*uDl,sub=abs(uSp)<.5?0.:exp(-pow((la-30.-hi)/5.,2.))+exp(-pow((la+30.-hi)/5.,2.));o=vec4(vec3(1.,.72,.36),sub*.26);
      float n=fbm(vec2(lo*.16-uT*.12,la*.3)),b=exp(-pow((la-ph)/(3.4+2.*n),2.));o=mix(o,vec4(vec3(.93,.97,1.),1.),clamp(b*(.35+1.15*n),0.,.93));
      float sl=smoothstep(.55,.25,abs(la-uDn))*step(.5,fract(lo/5.));o=mix(o,vec4(1.,.86,.3,1.),sl*.95);
      float rw=9.,row=floor(la/rw)+.5,c=row*rw,cs=cos(radians(c)),nx=max(6.,floor(360.*cs/15.)),sx=360./nx,ox=mod(row-.5,2.)*.5,ix=floor(lo/sx+ox)+.5-ox,cx=ix*sx;
      vec2 d=wind(c,uDl*amp(cx)),p=vec2((lo-cx)*cs,la-c);float f=fract(uT*.28+hash(vec2(row,ix)));p-=d*(f-.5)*5.;float al=dot(p,d),ac=abs(dot(p,vec2(-d.y,d.x)));
      float ar=max(step(-3.,al)*step(al,1.6)*smoothstep(.55,.25,ac),step(1.3,al)*smoothstep(.0,.3,(3.6-al)*.62-ac));
      o=mix(o,vec4(1.),ar*sin(3.1416*f)*.9*step(abs(c),80.));gl_FragColor=vec4(o.rgb,o.a*uA);}` }));
  labMesh.visible = false; labMesh.renderOrder = 3; S.add(labMesh); let labT = 0;

  /* ---------- 鏡頭：取景偏移、飛行、太陽 ---------- */
  const frame = { x: -0.4, y: 0, tx: -0.4, ty: 0 };
  let nightT = 0, nightTarget = 0, kopT = 0, kopTarget = 0;
  let fly = null;
  const tmp = new THREE.Vector3(), tmp2 = new THREE.Vector3(), tmp3 = new THREE.Vector3(), right = new THREE.Vector3(), cup = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
  function applyFrame() {
    C.setViewOffset(W(), H(), frame.x * W() * 0.5, frame.y * H() * 0.5, W(), H());
    C.updateProjectionMatrix();
  }
  function updateSun() {
    const f = tmp.copy(C.position).normalize();
    right.crossVectors(up, f).normalize(); // 畫面右方
    cup.crossVectors(f, right).normalize(); // 畫面上方
    // 白天：太陽在鏡頭左上方，地面看得到斜射的光影；夜晚：太陽轉到星球右後方，留一道晨昏線
    // 白天：太陽在鏡頭左上方，地面看得到斜射的光影；夜晚：太陽轉到星球後方偏右，右緣留一道晨昏線
    const day = tmp2.copy(f).addScaledVector(right, -0.62 * 2.2).addScaledVector(cup, 0.42 * 2.2).normalize();
    const nite = tmp3.copy(f).multiplyScalar(-0.8).addScaledVector(right, 0.85).addScaledVector(cup, 0.2).normalize();
    sun.copy(day).lerp(nite, nightT).normalize();
  }

  /* ---------- 地點標籤 ---------- */
  let pins = [];
  function setPins(list) {
    pinLayer.innerHTML = '';
    pins = list.map((p) => {
      const el = document.createElement('button');
      el.type = 'button';
      el.className = `gpin gpin-${p.kind || 'region'}`;
      el.innerHTML = `<span>${p.label}</span><i></i><b></b>`;
      el.setAttribute('aria-label', p.aria || p.label);
      el.addEventListener('click', (ev) => { ev.stopPropagation(); onPin?.(p.id); });
      pinLayer.appendChild(el);
      return { ...p, el, w: dirOf(p.at[0], p.at[1]).multiplyScalar(1.012), on: false };
    });
  }
  let pinTick = 0;
  function updatePins() {
    if (!pins.length) return;
    const w = W(), h = H(), cam = C.position, d = cam.length();
    const shown = [];
    for (const p of pins) {
      const facing = p.w.clone().normalize().dot(tmp.copy(cam).sub(p.w).normalize());
      const minD = p.minDist ?? 0, maxD = p.maxDist ?? 99;
      let vis = facing > 0.2 && d >= minD && d <= maxD && !p.hidden;
      if (vis) {
        const s = p.w.clone().project(C);
        const x = (s.x * 0.5 + 0.5) * w, y = (-s.y * 0.5 + 0.5) * h;
        p.el.style.transform = `translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,0) translate(-50%,-100%)`;
        p.x = x; p.y = y;
        vis = x > 10 && x < w - 10 && y > 40 && y < h - 6;
      }
      p.vis = vis;
    }
    // 每幾格重算一次標籤重疊：重要的（區域、被選取的）先放，撞到的就先藏起來
    if (pinTick++ % 6 === 0) {
      const order = pins.filter((p) => p.vis).sort((a, b) => (b.prio || 0) - (a.prio || 0));
      for (const p of order) {
        const r = { l: p.x - p.el.offsetWidth / 2 - 4, r: p.x + p.el.offsetWidth / 2 + 4, t: p.y - p.el.offsetHeight - 2, b: p.y + 2 };
        const blocked = (p.avoid || []).some((a) => r.l < a.right && r.r > a.left && r.t < a.bottom && r.b > a.top);
        if (blocked || shown.some((q) => r.l < q.r && r.r > q.l && r.t < q.b && r.b > q.t)) { p.ok = false; continue; }
        p.ok = true; shown.push(r);
      }
    }
    for (const p of pins) {
      const on = p.vis && p.ok !== false;
      if (on !== p.on) { p.on = on; p.el.classList.toggle('on', on); p.el.tabIndex = on ? 0 : -1; }
    }
  }
  let avoidRects = [];
  function setAvoid(rects) { avoidRects = rects; for (const p of pins) p.avoid = rects; }

  /* ---------- 點地圖查詢 ---------- */
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  let down = null;
  const el = R.domElement;
  const onDown = (e) => { down = { x: e.clientX, y: e.clientY, t: performance.now() }; ctl.autoRotate = false; };
  const onUp = (e) => {
    if (!down) return;
    const moved = Math.hypot(e.clientX - down.x, e.clientY - down.y), dt = performance.now() - down.t;
    down = null;
    if (moved > 6 || dt > 600 || fly) return;
    const rect = el.getBoundingClientRect();
    ndc.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    ray.setFromCamera(ndc, C);
    const hit = ray.intersectObject(planet, false)[0];
    if (hit) { const [lon, lat] = lonLatOf(hit.point); onPick?.({ lon, lat, x: e.clientX - rect.left, y: e.clientY - rect.top }); }
  };
  el.addEventListener('pointerdown', onDown);
  el.addEventListener('pointerup', onUp);

  /* ---------- 捲動導覽 ---------- */
  let scrub = null;
  const cam = { dir: C.position.clone().normalize(), dist: C.position.length() }, peek = { x: 0, y: 0, on: false };
  function slerp(a, b, k) {
    const w = a.angleTo(b); if (w < 1e-5) return b.clone();
    const s = Math.sin(w); return a.clone().multiplyScalar(Math.sin((1 - k) * w) / s).addScaledVector(b, Math.sin(k * w) / s).normalize();
  }
  /* 現象箭頭：沿大圓弧飛的流動線條（風、板塊、洋流） */
  const arrows = [];
  function setArrows(list) {
    for (const a of list) {
      const A = dirOf(...a.from), B = dirOf(...a.to), pts = [], n = 40, ang = A.angleTo(B);
      for (let i = 0; i <= n; i++) { const t = i / n; pts.push(slerp(A, B, t).multiplyScalar(1.018 + Math.sin(Math.PI * t) * ang * (a.lift ?? 0.12))); }
      const curve = new THREE.CatmullRomCurve3(pts), w = a.w ?? 0.005, u = { uA: { value: 0 }, uT: { value: 0 }, uC: { value: new THREE.Color(a.color) } };
      const mat = new THREE.ShaderMaterial({ uniforms: u, transparent: true, depthWrite: false,
        vertexShader: 'varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
        fragmentShader: 'uniform float uA,uT;uniform vec3 uC;varying vec2 vUv;void main(){float f=fract(vUv.x*3.-uT*.55);float d=.34+.66*smoothstep(.0,.75,f)*smoothstep(1.,.88,f);gl_FragColor=vec4(uC*1.15,uA*d*smoothstep(0.,.16,vUv.x));}' });
      const g = new THREE.Group(); g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 60, w, 8), mat));
      const head = new THREE.Mesh(new THREE.ConeGeometry(w * 3.6, w * 10, 16), new THREE.MeshBasicMaterial({ color: new THREE.Color(a.color), transparent: true, opacity: 0 }));
      head.position.copy(pts[n]); head.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), curve.getTangent(1)); g.add(head);
      g.visible = false; S.add(g); arrows.push({ ...a, g, u, head, v: 0, t: 0 });
    }
  }

  /* ---------- 主迴圈 ---------- */
  let raf = 0, last = performance.now(), disposed = false, ready = false;
  function tick(now) {
    raf = requestAnimationFrame(tick);
    const dt = Math.min((now - last) / 1000, 0.1); last = now;
    if (scrub) {
      // 捲動導覽：鏡頭追著捲動位置算出來的目標走，拖曳時可以暫時偏開，放手會彈回
      const k = reduceMotion ? 1 : 1 - Math.exp(-dt * 7);
      cam.dir.copy(slerp(cam.dir, scrub.dir, k)); cam.dist += (scrub.dist - cam.dist) * k;
      if (!peek.on) { const b = Math.exp(-dt * 3.2); peek.x *= b; peek.y *= b; }
      const [lo, la] = lonLatOf(cam.dir);
      C.position.copy(dirOf(lo - peek.x, THREE.MathUtils.clamp(la + peek.y, -80, 80)).multiplyScalar(cam.dist));
      C.lookAt(0, 0, 0);
    } else if (fly) {
      const u = Math.min((now - fly.t0) / fly.ms, 1), k = ease(u);
      const dir = fly.a.clone().lerp(fly.b, k).normalize(); // 方向沿大圓弧
      const lift = Math.sin(Math.PI * k) * fly.lift;
      C.position.copy(dir.multiplyScalar(THREE.MathUtils.lerp(fly.da, fly.db, k) + lift));
      C.lookAt(0, 0, 0);
      if (u >= 1) { fly = null; ctl.enabled = true; ctl.update(); }
    } else ctl.update();
    const kf = 1 - Math.exp(-dt * 4);
    frame.x += (frame.tx - frame.x) * kf; frame.y += (frame.ty - frame.y) * kf;
    nightT += (nightTarget - nightT) * (1 - Math.exp(-dt * 2.5));
    kopT += (kopTarget - kopT) * (1 - Math.exp(-dt * 5));
    U.uKop.value = kopT; U.uNight.value = nightT;
    if (!reduceMotion) U.uCloudU.value = (U.uCloudU.value + dt * 0.0016) % 1;
    ctl.rotateSpeed = THREE.MathUtils.clamp((C.position.length() - 1) * 0.35, 0.08, 0.8);
    for (const a of arrows) { a.v += (a.t - a.v) * (1 - Math.exp(-dt * 5)); a.g.visible = a.v > 0.01; a.u.uA.value = a.v; a.head.material.opacity = a.v; if (!reduceMotion) a.u.uT.value = now / 1000; }
    LU.uA.value += (labT - LU.uA.value) * (1 - Math.exp(-dt * 5)); labMesh.visible = LU.uA.value > 0.01; if (!reduceMotion) LU.uT.value = now / 1000; clouds.visible = LU.uA.value < 0.5;
    applyFrame();
    updateSun();
    stars.position.copy(C.position);
    if (ready) { comp.render(dt); updatePins(); }
  }

  Promise.all([load(`land-${tag}.jpg`, true), load(`ocean-${tag}.jpg`, true), load(`relief-${tag}.png`), load(`mask-${tag}.png`), load('clouds-2k.jpg'), load('lights-2k.jpg'), load('koppen-2k.png', true)])
    .then(([col, ocn, hgt, msk, cld, lit, kop]) => {
      if (disposed) { [col, ocn, hgt, msk, cld, lit, kop].forEach((t) => t.dispose()); return; }
      cld.wrapS = THREE.RepeatWrapping;
      U.uCol.value = col; U.uO.value = ocn; U.uH.value = hgt; U.uM.value = msk; U.uC.value = cld; U.uL.value = lit; U.uK.value = kop;
      ready = true;
      onReady?.();
    })
    .catch((e) => onError?.(String(e.message || e)));
  raf = requestAnimationFrame(tick);

  const ro = new ResizeObserver(() => {
    const w = W(), h = H();
    R.setSize(w, h); comp.setSize(w, h); bloom?.setSize(w, h);
    C.aspect = w / h; applyFrame();
  });
  ro.observe(container);

  return {
    /** 飛到某個經緯度，dist 是離球心距離 */
    flyTo(lon, lat, dist = 2.6, ms = 1700) {
      const b = dirOf(lon, lat);
      const a = C.position.clone().normalize();
      const da = C.position.length();
      const ang = a.angleTo(b);
      if (reduceMotion) { C.position.copy(b.multiplyScalar(dist)); C.lookAt(0, 0, 0); ctl.update(); return; }
      ctl.enabled = false;
      fly = { a, b, da, db: dist, t0: performance.now(), ms: ms * (0.6 + Math.min(ang / Math.PI, 1) * 0.6), lift: Math.min(ang / Math.PI, 1) * 1.2 };
    },
    /** 取景偏移：x 為負時星球偏右（給左邊的文字留位置） */
    setFrame(x, y = 0) { frame.tx = x; frame.ty = y; },
    setNight(on) { nightTarget = on ? 1 : 0; },
    setClimate(on) { kopTarget = on ? 1 : 0; },
    setAutoRotate(on) { ctl.autoRotate = on && !reduceMotion; },
    /** 捲動導覽：直接給目標方向與距離；null 會回到自由探索 */
    setScrub(a, b, k, dist) { const dir = slerp(dirOf(...a), dirOf(...b), k); ctl.enabled = false; fly = null; if (!scrub) { cam.dir.copy(C.position).normalize(); cam.dist = C.position.length(); } scrub = { dir, dist }; },
    freeLook() { scrub = null; ctl.enabled = true; ctl.update(); },
    jump() { if (scrub) { cam.dir.copy(scrub.dir); cam.dist = scrub.dist; } },
    peek(dx, dy, on) { peek.on = on; const k = (C.position.length() - 1) * 0.16; peek.x = THREE.MathUtils.clamp(peek.x + dx * k, -60, 60); peek.y = THREE.MathUtils.clamp(peek.y + dy * k, -40, 40); },
    /** 實驗圖層：{ lag: 延遲後的直射緯度, sun: 目前直射緯度, spin: 1｜0｜-1 }；傳 null 關閉 */
    setLab(v) { if (!v) { labT = 0; return; } labT = 1; LU.uDl.value = v.lag; LU.uDn.value = v.sun; LU.uSp.value = v.spin; },
    movePin(id, at) { const p = pins.find((q) => q.id === id); if (p) p.w = dirOf(at[0], at[1]).multiplyScalar(1.02); },
    lookFrom(lon, lat, dist) { scrub = { dir: dirOf(lon, lat), dist }; ctl.enabled = false; },
    setArrows, showArrows(ids) { for (const a of arrows) a.t = ids.includes(a.id) ? 1 : 0; },
    showPins(ids) { for (const p of pins) p.hidden = ids ? !ids.includes(p.id) : p.kind === 'note'; },
    setPins,
    setAvoid,
    highlight(id) { for (const p of pins) { p.el.classList.toggle('sel', p.id === id); p.prio = p.id === id ? 10 : p.basePrio ?? p.prio; } },
    /** 截圖或測試用：目前鏡頭看著的經緯度 */
    view() { const [lon, lat] = lonLatOf(C.position); return { lon, lat, dist: C.position.length() }; },
    dispose() {
      disposed = true;
      cancelAnimationFrame(raf); ro.disconnect(); ctl.dispose();
      el.removeEventListener('pointerdown', onDown); el.removeEventListener('pointerup', onUp);
      S.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); });
      Object.values(U).forEach((u) => u.value?.isTexture && u.value.dispose());
      comp.dispose?.(); rt.dispose(); R.dispose(); el.remove(); pinLayer.innerHTML = '';
    },
  };
}
