'use client';
import { REGIONS } from '@/content/planet';
import type { Pick } from './ClimatePop';

/** 沒有 WebGL 時的平面地圖：等距圓柱投影，經緯度直接換成百分比位置 */
export default function FlatMap({ region, climate, onRegion, onPick }: { region: string | null; climate?: boolean; onRegion: (id: string) => void; onPick: (p: Pick) => void }) {
  const pos = (lon: number, lat: number) => ({ left: `${((lon + 180) / 360) * 100}%`, top: `${((90 - lat) / 180) * 100}%` });
  return (
    <div className="pl-flat">
      <div className="pl-flat-map" onClick={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        onPick({ lon: ((e.clientX - r.left) / r.width) * 360 - 180, lat: 90 - ((e.clientY - r.top) / r.height) * 180 });
      }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/planet/map-2k.jpg" alt="鴨到餃星球的平面地圖：四塊大陸與赤道中央海" />
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {climate && <img className="kop" src="/planet/koppen-2k.png" alt="氣候類型分布圖" />}
        {REGIONS.map((r) => (
          <button key={r.id} className={`gpin on${region === r.id ? ' sel' : ''}`} style={{ ...pos(...r.at), transform: 'translate(-50%,-100%)' }} onClick={(e) => { e.stopPropagation(); onRegion(r.id); }}>
            <span>{r.name}</span><i /><b />
          </button>
        ))}
      </div>
    </div>
  );
}
