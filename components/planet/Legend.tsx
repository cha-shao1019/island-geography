'use client';
import { useEffect, useState } from 'react';
import { loadClimate, type Legend as L } from '@/lib/planet/climate';

export default function Legend() {
  const [l, setL] = useState<L | null>(null);
  useEffect(() => { loadClimate().then((x) => setL(x.L)).catch(() => {}); }, []);
  if (!l) return null;
  return (
    <ul className="pl-legend" aria-label="氣候類型圖例">
      {l.keys.map((k) => <li key={k}><i style={{ background: `rgb(${l.pal[k].join(',')})` }} />{l.names[k]}</li>)}
    </ul>
  );
}
