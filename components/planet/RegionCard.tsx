'use client';
import Link from 'next/link';
import type { Region, Site } from '@/content/planet';

export default function RegionCard({ r, sites, tour, onClose }: {
  r: Region; sites: Site[];
  tour?: { i: number; n: number; go: (d: number) => void };
  onClose: () => void;
}) {
  return (
    <aside className="pl-card" data-avoid aria-live="polite" key={r.id}>
      <div className="pl-card-top">
        <small>{tour ? `導覽 ${String(tour.i + 1).padStart(2, '0')} / ${tour.n}` : '區域'}</small>
        <button className="pl-x" onClick={onClose} aria-label={tour ? '結束導覽' : '關閉區域介紹'}>×</button>
      </div>
      <h2>{r.name}</h2>
      <div className="pl-like">就像現實中的：{r.like}</div>
      <p>{r.lead}</p>
      <dl>
        <div><dt>氣候</dt><dd>{r.climate.join('、')}</dd></div>
        <div><dt>地形</dt><dd>{r.landforms.join('、')}</dd></div>
        <div><dt>課綱</dt><dd>{r.codes.join('、')}</dd></div>
      </dl>
      {sites.length > 0 && (
        <div className="pl-sites">
          <h3>近景地點</h3>
          <ul>
            {sites.map((s) => (
              <li key={s.id}>
                {s.href ? <Link href={s.href} className="go">{s.name}<span>進入 →</span></Link> : <span className="soon">{s.name}<span>製作中</span></span>}
                <em>{s.teaches}</em>
              </li>
            ))}
          </ul>
        </div>
      )}
      {tour && (
        <div className="pl-tour">
          <button onClick={() => tour.go(-1)} aria-label="上一個區域">←</button>
          <span className="pl-bars">{Array.from({ length: tour.n }, (_, i) => <i key={i} className={i <= tour.i ? 'on' : ''} />)}</span>
          <button className="pri" onClick={() => tour.go(1)}>{tour.i === tour.n - 1 ? '回到第一區' : '下一區 →'}</button>
        </div>
      )}
    </aside>
  );
}
