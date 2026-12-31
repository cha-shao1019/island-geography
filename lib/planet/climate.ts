/**
 * 讀 public/planet/climate.bin（scripts/planet/gen.py 產生），查任一點的氣候並推算每月氣溫與雨量。
 * 每月數值是用最暖月、最冷月、年雨量和雨季型態推出來的教學近似值，不是逐月模擬。
 */
export interface Legend { keys: string[]; names: Record<string, string>; pal: Record<string, [number, number, number]>; grid: [number, number] }
export interface ClimateAt {
  lon: number; lat: number;
  key: string; name: string; land: boolean;
  elev: number; warm: number; cold: number; rain: number;
  /** 12 個月，1 月到 12 月 */
  months: { t: number; p: number }[];
}

let cache: Promise<{ dv: DataView; L: Legend }> | null = null;
export function loadClimate() {
  cache ??= Promise.all([
    fetch('/planet/climate.bin').then((r) => { if (!r.ok) throw new Error('氣候資料載入失敗'); return r.arrayBuffer(); }),
    fetch('/planet/legend.json').then((r) => r.json() as Promise<Legend>),
  ]).then(([b, L]) => ({ dv: new DataView(b), L }));
  return cache;
}

export async function climateAt(lon: number, lat: number): Promise<ClimateAt> {
  const { dv, L } = await loadClimate();
  const [GW, GH] = L.grid;
  const x = Math.min(GW - 1, Math.max(0, Math.floor(((((lon + 180) % 360) + 360) % 360) / 360 * GW)));
  const y = Math.min(GH - 1, Math.max(0, Math.floor((90 - lat) / 180 * GH)));
  const o = (y * GW + x) * 8;
  const ci = dv.getUint8(o), warm = dv.getInt8(o + 1), cold = dv.getInt8(o + 2), s = dv.getInt8(o + 3) / 127, rain = dv.getUint16(o + 4, true), elev = dv.getInt16(o + 6, true);
  const land = elev > 0;
  const key = land ? L.keys[ci] : 'sea';
  // 北半球 7 月最熱，南半球 1 月最熱；雨季型態 s>0 夏雨、s<0 冬雨
  const peak = lat >= 0 ? 6 : 0;
  const months = Array.from({ length: 12 }, (_, m) => {
    const c = Math.cos(((m - peak) / 12) * Math.PI * 2);
    return { t: (warm + cold) / 2 + ((warm - cold) / 2) * c, p: Math.max(0, (rain / 12) * (1 + s * c)) };
  });
  return { lon, lat, key, name: land ? L.names[key] : '海洋', land, elev, warm, cold, rain, months };
}

/** 把經緯度寫成「北緯 23.6°、東經 126.6°」 */
export function fmtLonLat(lon: number, lat: number) {
  const a = (v: number) => Math.abs(v).toFixed(1);
  return `${lat >= 0 ? '北緯' : '南緯'} ${a(lat)}°、${lon >= 0 ? '東經' : '西經'} ${a(lon)}°`;
}
