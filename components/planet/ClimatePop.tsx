'use client';
import { useEffect, useState } from 'react';
import { climateAt, fmtLonLat, type ClimateAt } from '@/lib/planet/climate';

export interface Pick { lon: number; lat: number; x?: number; y?: number }

/** 雨溫圖：長條是每月雨量，折線是每月氣溫 */
function Chart({ c }: { c: ClimateAt }) {
  const w = 268, h = 128, l = 30, r = 30, t = 10, b = 20, iw = w - l - r, ih = h - t - b;
  const pMax = Math.max(100, Math.ceil(Math.max(...c.months.map((m) => m.p)) / 100) * 100);
  const tMin = Math.min(-10, Math.floor(Math.min(...c.months.map((m) => m.t)) / 10) * 10), tMax = Math.max(30, Math.ceil(Math.max(...c.months.map((m) => m.t)) / 10) * 10);
  const x = (i: number) => l + (i + 0.5) * (iw / 12), yT = (v: number) => t + ih * (1 - (v - tMin) / (tMax - tMin)), yP = (v: number) => t + ih * (1 - v / pMax);
  const line = c.months.map((m, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${yT(m.t).toFixed(1)}`).join('');
  return (
    <svg className="pl-chart" viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`雨溫圖：最暖月 ${c.warm} 度、最冷月 ${c.cold} 度、年雨量 ${c.rain} 毫米`}>
      {[0, 0.5, 1].map((f) => <line key={f} x1={l} x2={w - r} y1={t + ih * f} y2={t + ih * f} className="grid" />)}
      {c.months.map((m, i) => <rect key={i} x={x(i) - 6} width={12} y={yP(m.p)} height={t + ih - yP(m.p)} className="rain" rx={2} />)}
      <path d={line} className="temp" />
      {c.months.map((m, i) => <circle key={i} cx={x(i)} cy={yT(m.t)} r={2.2} className="tdot" />)}
      {[0, 2, 4, 6, 8, 10].map((i) => <text key={i} x={x(i)} y={h - 5} className="ax" textAnchor="middle">{i + 1}月</text>)}
      <text x={l - 5} y={t + 8} className="ax t" textAnchor="end">{tMax}°</text>
      <text x={l - 5} y={t + ih} className="ax t" textAnchor="end">{tMin}°</text>
      <text x={w - r + 5} y={t + 8} className="ax p">{pMax}</text>
      <text x={w - r + 5} y={t + ih} className="ax p">mm</text>
    </svg>
  );
}

export default function ClimatePop({ p, onClose }: { p: Pick; onClose: () => void }) {
  const [c, setC] = useState<ClimateAt | null>(null);
  const [err, setErr] = useState('');
  useEffect(() => { setC(null); climateAt(p.lon, p.lat).then(setC).catch((e) => setErr(String(e.message || e))); }, [p.lon, p.lat]);
  return (
    <aside className="pl-pop" data-avoid aria-live="polite">
      <div className="pl-card-top"><small>{fmtLonLat(p.lon, p.lat)}</small><button className="pl-x" onClick={onClose} aria-label="關閉氣候資料">×</button></div>
      {err && <p>{err}</p>}
      {c && !c.land && <><h3>海洋</h3><p>水深約 {Math.abs(c.elev).toLocaleString()} 公尺。點陸地可以看當地的雨溫圖。</p></>}
      {c && c.land && (
        <>
          <h3>{c.name}</h3>
          <dl className="pl-nums">
            <div><dt>海拔</dt><dd>{c.elev.toLocaleString()} m</dd></div>
            <div><dt>最暖月</dt><dd>{c.warm}°C</dd></div>
            <div><dt>最冷月</dt><dd>{c.cold}°C</dd></div>
            <div><dt>年雨量</dt><dd>{c.rain.toLocaleString()} mm</dd></div>
          </dl>
          <Chart c={c} />
          <p className="pl-note">這是星球簡化模型推出來的數值，用來比較不同地方的差異。</p>
        </>
      )}
    </aside>
  );
}
