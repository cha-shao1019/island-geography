'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { REGIONS, SEAS, SITES, regionById, sitesOf, type Region } from '@/content/planet';
import ClimatePop, { type Pick } from './ClimatePop';
import RegionCard from './RegionCard';
import FlatMap from './FlatMap';
import Legend from './Legend';
import '@/app/planet.css';

/** 導覽順序：從家鄉島出發，沿著北大陸走一圈，再到南方與新大陸 */
const TOUR = ['home', 'monsoon-east', 'arc', 'archipelago', 'subcontinent', 'roof', 'dry-belt', 'west-coast', 'interior', 'south', 'new-north', 'new-south', 'lone'];

type Mode = 'intro' | 'tour' | 'explore';
type Layer = 'natural' | 'climate' | 'night';
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Globe = any;

function hasWebGL() {
  try { const c = document.createElement('canvas'); return !!(c.getContext('webgl2') || c.getContext('webgl')); } catch { return false; }
}

export default function PlanetApp({ initialRegion }: { initialRegion?: string }) {
  const stageRef = useRef<HTMLDivElement>(null), pinsRef = useRef<HTMLDivElement>(null);
  const g = useRef<Globe>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'flat'>('loading');
  const [mode, setMode] = useState<Mode>(initialRegion ? 'explore' : 'intro');
  const [region, setRegion] = useState<string | null>(initialRegion ?? null);
  const [layer, setLayer] = useState<Layer>('natural');
  const [pick, setPick] = useState<Pick | null>(null);
  const [mobile, setMobile] = useState(false);
  const [err, setErr] = useState('');

  const R = region ? regionById(region) : undefined;
  const tourIdx = region ? TOUR.indexOf(region) : -1;

  /* 建立 3D 星球；沒有 WebGL 就改用 2D 地圖 */
  useEffect(() => {
    document.body.classList.add('planet');
    const mq = window.matchMedia('(max-width: 760px)');
    const onMq = () => setMobile(mq.matches); onMq(); mq.addEventListener('change', onMq);
    let disposed = false;
    const q = new URLSearchParams(window.location.search).get('q');
    if (q === 'flat' || !hasWebGL()) { setStatus('flat'); return () => { document.body.classList.remove('planet'); mq.removeEventListener('change', onMq); }; }
    (async () => {
      try {
        const lite = q === 'high' ? false : q === 'low' ? true : window.innerWidth < 760 || (navigator.hardwareConcurrency ?? 8) <= 4;
        const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        const { createGlobe } = await import('@/lib/planet/globe.js');
        if (disposed || !stageRef.current || !pinsRef.current) return;
        g.current = createGlobe({
          container: stageRef.current, pinLayer: pinsRef.current, lite, reduceMotion,
          onReady: () => !disposed && setStatus('ready'),
          onError: (m: string) => { setErr(m); setStatus('flat'); },
          onPick: (p: Pick) => { setMode((m) => (m === 'intro' ? 'explore' : m)); setPick(p); },
          onPin: (id: string) => pinClick.current(id),
        });
        g.current.setPins([
          ...REGIONS.map((r) => ({ id: r.id, label: r.name, at: r.at, prio: 5, basePrio: 5, kind: 'region', aria: `${r.name}（像現實中的${r.like}）` })),
          ...SEAS.map((s) => ({ id: s.id, label: s.name, at: s.at, prio: 2, basePrio: 2, kind: 'sea', minDist: 3.2 })),
          ...SITES.filter((s) => s.id !== 'home').map((s) => ({ id: `site:${s.id}`, label: s.name, at: s.at, prio: 1, basePrio: 1, kind: 'site', maxDist: 2.9 })),
        ]);
      } catch (e) {
        console.error(e);
        setErr(String((e as Error)?.message || e));
        setStatus('flat');
      }
    })();
    return () => { disposed = true; g.current?.dispose(); g.current = null; document.body.classList.remove('planet'); mq.removeEventListener('change', onMq); };
  }, []);

  /* 鏡頭跟著模式與選取的區域走 */
  useEffect(() => {
    const e = g.current; if (!e || status !== 'ready') return;
    const k = mobile ? 1.32 : 1;
    if (mode === 'intro') {
      e.setFrame(mobile ? 0 : -0.4, mobile ? 0.24 : 0); e.setAutoRotate(true); e.highlight(null);
      e.flyTo(62, 22, mobile ? 6.4 : 4.3);
    } else {
      e.setAutoRotate(false);
      e.setFrame(R ? (mobile ? 0 : 0.24) : 0, R && mobile ? 0.34 : 0);
      if (R) { e.highlight(R.id); e.flyTo(R.at[0], R.at[1], R.zoom * k); } else e.highlight(null);
    }
  }, [mode, R, mobile, status]);

  useEffect(() => { g.current?.setClimate(layer === 'climate'); g.current?.setNight(layer === 'night'); }, [layer, status]);

  /* 網址同步：/region/區域；保留查詢字串 */
  useEffect(() => {
    try { window.history.replaceState(null, '', (region && mode !== 'intro' ? `/region/${region}` : '/') + window.location.search); } catch {}
  }, [region, mode]);

  /* 標籤避開文字區塊 */
  useEffect(() => {
    const upd = () => g.current?.setAvoid([...document.querySelectorAll('[data-avoid]')].map((el) => el.getBoundingClientRect()));
    upd(); const t = setInterval(upd, 600); return () => clearInterval(t);
  }, [mode, region, pick, layer]);

  const choose = useCallback((id: string | null) => { setPick(null); setRegion(id); setMode((m) => (m === 'intro' ? 'explore' : m)); }, []);
  const pinClick = useRef<(id: string) => void>(() => {});
  pinClick.current = (id: string) => {
    if (id.startsWith('site:')) {
      const s = SITES.find((x) => `site:${x.id}` === id);
      if (s?.href) { window.location.href = s.href; return; }
      if (s && regionById(s.region)) choose(s.region);
      return;
    }
    if (regionById(id)) choose(id);
  };

  const go = (d: number) => {
    const i = tourIdx < 0 ? 0 : (tourIdx + d + TOUR.length) % TOUR.length;
    setPick(null); setRegion(TOUR[i]);
  };
  const startTour = () => { setMode('tour'); setPick(null); setRegion(TOUR[0]); };
  const explore = () => { setMode('explore'); setRegion(null); };
  const home = () => { setMode('intro'); setRegion(null); setPick(null); };

  useEffect(() => {
    const k = (ev: KeyboardEvent) => {
      if ((ev.target as HTMLElement)?.closest?.('input,textarea')) return;
      if (mode === 'tour' && ev.key === 'ArrowRight') go(1);
      if (mode === 'tour' && ev.key === 'ArrowLeft') go(-1);
      if (ev.key === 'Escape') { if (pick) setPick(null); else if (region) setRegion(null); }
    };
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k);
  });

  const flat = status === 'flat';
  return (
    <div className={`pl pl-${mode}${R ? ' has-card' : ''}${pick ? ' pl-pick' : ''}${flat ? ' is-flat' : ''}`}>
      <div className="pl-stage" ref={stageRef} aria-hidden={flat} />
      <div className="pl-pins" ref={pinsRef} />
      {flat && <FlatMap region={region} climate={layer === 'climate'} onRegion={choose} onPick={setPick} />}
      <div className="pl-shade" />

      <header className="pl-top" data-avoid>
        <button className="pl-brand" onClick={home} aria-label="回到星球首頁"><span className="pl-dot" />蓋婭<span className="pl-brand-sub">・地理星球</span></button>
        <nav className="pl-nav" aria-label="主選單">
          <button className={mode === 'tour' ? 'on' : ''} onClick={startTour}>導覽</button>
          <button className={mode === 'explore' ? 'on' : ''} onClick={explore}>探索星球</button>
          <Link href="/island">家鄉島</Link>
        </nav>
      </header>

      {mode === 'intro' && (
        <section className="pl-hero" data-avoid>
          <div className="pl-step"><span>13 個區域</span><span className="pl-bars">{TOUR.map((t, i) => <i key={t} className={i === 0 ? 'on' : ''} />)}</span></div>
          <h1><span>一顆星球，</span><span>讀完<em>整本地理</em>。</span></h1>
          <p className="pl-lead">蓋婭是希臘神話裡的大地女神，這顆星球就用她命名。四塊大陸、一片赤道中央海、十六種氣候。每一個區域都對到高中地理課綱，也對到現實世界的一個地方。</p>
          <div className="pl-cta">
            <button className="pri" onClick={startTour}>開始導覽</button>
            <button onClick={explore}>直接探索星球</button>
          </div>
          <p className="pl-hint">{flat ? '你的裝置沒有開啟 3D 顯示，下面是平面地圖。' : '拖曳可以旋轉星球，捲動或兩指可以縮放，點地面看當地的氣候。'}</p>
        </section>
      )}

      {R && <RegionCard r={R as Region} sites={sitesOf(R.id)} tour={mode === 'tour' ? { i: tourIdx, n: TOUR.length, go } : undefined} onClose={() => (mode === 'tour' ? home() : setRegion(null))} />}

      {mode !== 'intro' && (
        <div className="pl-tools" data-avoid>
          <div className="pl-seg" role="radiogroup" aria-label="圖層">
            {([['natural', '自然景觀'], ['climate', '氣候類型'], ['night', '夜晚燈光']] as [Layer, string][]).map(([k, n]) => (
              <button key={k} role="radio" aria-checked={layer === k} className={layer === k ? 'on' : ''} onClick={() => setLayer(k)} disabled={flat && k !== 'natural' && k !== 'climate'}>{n}</button>
            ))}
          </div>
          {layer === 'climate' && <Legend />}
          {!R && !pick && <p className="pl-tip">點一個區域名稱看介紹，或點地面看當地的雨溫圖。</p>}
        </div>
      )}

      {pick && <ClimatePop p={pick} onClose={() => setPick(null)} />}

      {status === 'loading' && <div className="pl-loading" role="status">正在生成星球…</div>}
      {err && <div className="pl-err" role="alert">3D 星球沒辦法顯示，已改用平面地圖。（{err}）</div>}
    </div>
  );
}
