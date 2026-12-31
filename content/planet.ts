/**
 * 鴨到餃・地理星球的地點樹：星球 → 區域 → 地點。
 * 位置用經緯度（at: [經度, 緯度]）。on 標出這個點應該在陸地或海上，
 * 重新產生星球後 `python3 scripts/planet/gen.py` 會逐一檢查，印出「!!」的就是落錯地方。
 * 課綱代碼依國家教育研究院公布的 108 課綱社會領域（地理）學習內容。
 */

export type LonLat = [number, number];

export interface Region {
  id: string;
  name: string;
  /** 現實世界中可以對照的地方 */
  like: string;
  at: LonLat;
  on: 'land' | 'sea';
  /** 鏡頭飛過去時離球心的距離（星球半徑 = 1） */
  zoom: number;
  climate: string[];
  landforms: string[];
  /** 課綱學習內容代碼 */
  codes: string[];
  /** 一句話：在這一區看什麼 */
  lead: string;
}

export interface Site {
  id: string;
  name: string;
  region: string;
  at: LonLat;
  on: 'land' | 'sea' | 'any';
  teaches: string;
  /** 已經做好的近景地點，點了會進去 */
  href?: string;
}

export interface Sea {
  id: string;
  name: string;
  like: string;
  at: LonLat;
  on: 'sea' | 'land';
  lead: string;
}

export const REGIONS: Region[] = [
  { id: 'west-coast', name: '北大陸西岸', like: '西歐、北歐、地中海沿岸', at: [-44, 50], on: 'land', zoom: 2.6, climate: ['溫帶海洋性', '地中海型'], landforms: ['峽灣', '冰河 U 形谷', '褶皺高山', '內海'], codes: ['地Cf'], lead: '西風從海上吹來，冬天不冷、夏天不熱；南邊的內海沿岸夏天乾燥。' },
  { id: 'interior', name: '北大陸內陸', like: '東歐、俄羅斯、中亞', at: [48, 55], on: 'land', zoom: 2.8, climate: ['溫帶大陸性', '溫帶草原', '副極地針葉林', '苔原'], landforms: ['大平原', '草原', '針葉林', '永凍土'], codes: ['地Ba'], lead: '離海越遠，冬夏溫差越大；從南到北依序是草原、森林、苔原。' },
  { id: 'roof', name: '世界屋脊', like: '青藏高原、喜馬拉雅山', at: [86, 32], on: 'land', zoom: 2.4, climate: ['高地氣候'], landforms: ['最高的褶皺山脈', '高原', '冰河'], codes: ['地Ba', '地Bb'], lead: '次大陸往北推擠出最高的山和高原，越往上越冷，景觀帶跟著垂直變化。' },
  { id: 'monsoon-east', name: '東岸季風區', like: '中國東部、朝鮮半島', at: [114, 33], on: 'land', zoom: 2.4, climate: ['溫帶季風', '副熱帶濕潤'], landforms: ['大河平原', '三角洲', '黃土高原', '盆地'], codes: ['地Cb'], lead: '夏天吹海風多雨、冬天吹陸風乾冷，大河平原養活稠密的人口。' },
  { id: 'arc', name: '東方島弧', like: '日本', at: [141, 38], on: 'land', zoom: 2.3, climate: ['溫帶季風'], landforms: ['火山列島', '海溝', '地震帶'], codes: ['地Cb', '地Bb'], lead: '海洋板塊隱沒到大陸底下，排出一串火山島和外海的深海溝。' },
  { id: 'home', name: '家鄉島', like: '臺灣', at: [126.6, 23.6], on: 'land', zoom: 2.2, climate: ['副熱帶季風', '颱風'], landforms: ['褶皺山脈', '沖積扇', '盆地', '河階', '潟湖', '海階'], codes: ['地Ca'], lead: '北回歸線經過的島，山高、河短、颱風多；可以進去看九種地形與人文。' },
  { id: 'archipelago', name: '南向半島與群島', like: '東南亞', at: [110, 3], on: 'land', zoom: 2.4, climate: ['熱帶雨林', '熱帶季風'], landforms: ['半島', '群島', '繁忙的海峽'], codes: ['地Cc'], lead: '赤道上的島群全年濕熱，海峽是貨船必經的要道。' },
  { id: 'subcontinent', name: '次大陸', like: '南亞（印度）', at: [80, 13], on: 'land', zoom: 2.5, climate: ['熱帶季風', '熱帶莽原'], landforms: ['大河平原', '高原'], codes: ['地Cc'], lead: '一塊往北漂的陸地，夏季風帶來大雨，乾季和雨季分得很清楚。' },
  { id: 'dry-belt', name: '乾燥帶', like: '西亞、北非', at: [36, 27], on: 'land', zoom: 2.6, climate: ['熱沙漠', '熱草原', '地中海型'], landforms: ['沙漠', '綠洲', '外來河', '海灣'], codes: ['地Ce'], lead: '副熱帶高壓下雨水最少，人們沿著外來河和綠洲生活。' },
  { id: 'south', name: '南大陸', like: '漠南非洲', at: [20, -14], on: 'land', zoom: 2.8, climate: ['熱帶雨林', '熱帶莽原', '沙漠'], landforms: ['赤道盆地', '裂谷高原', '莽原', '西岸涼流沙漠'], codes: ['地Ch'], lead: '從赤道往南是雨林、莽原、沙漠；東邊的大陸正從裂谷慢慢張裂。' },
  { id: 'new-north', name: '新大陸北段', like: '美國、加拿大', at: [-112, 42], on: 'land', zoom: 2.8, climate: ['溫帶大陸性', '地中海型', '副熱帶濕潤'], landforms: ['西部高山與盆地', '中央大平原', '東部古老山地'], codes: ['地Cg'], lead: '西邊高山擋住水氣，山後是乾燥盆地；中間的大平原是大農業帶。' },
  { id: 'new-south', name: '新大陸南段', like: '中南美洲', at: [-72, -18], on: 'land', zoom: 2.8, climate: ['熱帶雨林', '高地氣候', '沙漠', '溫帶'], landforms: ['西側長山脈', '赤道雨林盆地', '溫帶草原', '南端峽灣'], codes: ['地Ch'], lead: '一條長山脈貼著西岸，東邊是大雨林；西岸外的寒流造出沿海沙漠。' },
  { id: 'lone', name: '孤陸與雙島', like: '澳洲、紐西蘭', at: [130, -27], on: 'land', zoom: 2.6, climate: ['沙漠', '熱帶莽原', '溫帶海洋性'], landforms: ['內陸沙漠', '東部山脈', '珊瑚礁', '褶皺火山島'], codes: ['地Cd'], lead: '四面環海的古老大陸，內陸乾燥；東南的兩座島有高山和冰河。' },
];

export const SEAS: Sea[] = [
  { id: 'ocean-a', name: '大洋甲', like: '太平洋', at: [-172, 8], on: 'sea', lead: '最大的海洋，西側有海溝和島弧，中間有熱點火山鏈和環礁。' },
  { id: 'ocean-b', name: '大洋乙', like: '大西洋', at: [-52, 24], on: 'sea', lead: '中間一條中洋脊，脊上有一座裂谷火山島。' },
  { id: 'ocean-s', name: '南洋', like: '印度洋', at: [86, -22], on: 'sea', lead: '夏冬風向反轉最明顯，用來看季風。' },
  { id: 'central-sea', name: '中央海', like: '（地球上沒有）', at: [6, 14], on: 'sea', lead: '北大陸和南大陸之間的赤道海，內海經一道窄海峽通到這裡。' },
];

export const SITES: Site[] = [
  { id: 'home', name: '家鄉島', region: 'home', at: [126.6, 23.6], on: 'land', teaches: '臺灣的九種地形與人文', href: '/island' },
  { id: 'delta-city', name: '大河三角洲巨型都市', region: 'monsoon-east', at: [120, 31.5], on: 'land', teaches: '三角洲、人口稠密、世界都市' },
  { id: 'loess', name: '黃土高原與梯田', region: 'monsoon-east', at: [106, 37], on: 'land', teaches: '風積地形、水土流失' },
  { id: 'arc-volcano', name: '島弧火山與海溝', region: 'arc', at: [143, 39], on: 'land', teaches: '聚合板塊、地震、海嘯' },
  { id: 'karst', name: '喀斯特石灰岩', region: 'monsoon-east', at: [110, 25], on: 'land', teaches: '溶蝕地形' },
  { id: 'strait-port', name: '海峽港市', region: 'archipelago', at: [109, 4], on: 'land', teaches: '熱帶雨林、海峽要道、殖民港市' },
  { id: 'monsoon-plain', name: '季風大平原', region: 'subcontinent', at: [82, 15], on: 'land', teaches: '熱帶季風、稻作、人口' },
  { id: 'altitude', name: '高山垂直分帶', region: 'roof', at: [88, 29], on: 'land', teaches: '高地氣候、景觀帶垂直變化' },
  { id: 'oasis', name: '沙漠綠洲與外來河', region: 'dry-belt', at: [32, 26], on: 'land', teaches: '沙丘、乾谷、綠洲、灌溉' },
  { id: 'fjord', name: '峽灣與冰河谷', region: 'west-coast', at: [-21.5, 67.5], on: 'land', teaches: '冰河地形、峽灣港口' },
  { id: 'med-bay', name: '地中海港灣', region: 'west-coast', at: [1.5, 42.5], on: 'land', teaches: '地中海型氣候、夏乾作物' },
  { id: 'steppe-taiga', name: '草原與針葉林交界', region: 'interior', at: [55, 55], on: 'land', teaches: '溫帶大陸性、景觀帶交界、永凍土' },
  { id: 'rainforest', name: '赤道雨林盆地', region: 'south', at: [15, -2], on: 'land', teaches: '熱帶雨林、栽培業' },
  { id: 'rift', name: '裂谷與莽原', region: 'south', at: [44, -12], on: 'land', teaches: '張裂板塊、熱帶莽原' },
  { id: 'cold-current', name: '涼流沙漠與湧升流漁場', region: 'new-south', at: [-82.5, -24.5], on: 'land', teaches: '寒流、沿岸沙漠、漁場' },
  { id: 'plain-towns', name: '平原城鎮', region: 'new-north', at: [-102, 42], on: 'land', teaches: '大平原農業帶、中地體系' },
  { id: 'port-city', name: '港市', region: 'new-north', at: [-89, 35], on: 'land', teaches: '地價、土地利用、都市內部結構' },
  { id: 'outback-reef', name: '內陸沙漠與大堡礁', region: 'lone', at: [128, -26], on: 'land', teaches: '沙漠、珊瑚礁、特有種' },
  { id: 'twin-fjord', name: '雙島峽灣與火山', region: 'lone', at: [161, -47], on: 'land', teaches: '褶皺山脈、冰河、溫帶海洋性' },
  { id: 'atoll', name: '環礁與熱點火山鏈', region: 'ocean-a', at: [-152, 18], on: 'any', teaches: '熱點、環礁形成、聖嬰' },
  { id: 'ice-sheet', name: '極地冰原', region: 'poles', at: [40, -80], on: 'land', teaches: '冰原、海冰、氣候變遷' },
];

/** 星球層本身教的課綱（不屬於單一區域） */
export const PLANET_TOPICS: { code: string; name: string; how: string }[] = [
  { code: '地Ba-Ⅴ-1', name: '氣候要素', how: '點星球上任一點，看那裡的雨溫圖' },
  { code: '地Ba-Ⅴ-3', name: '氣候類型', how: '打開「氣候類型」圖層' },
  { code: '地Ba-Ⅴ-4', name: '氣候與自然景觀帶', how: '從赤道看到極地，顏色就是景觀帶' },
  { code: '地Bb-Ⅴ-1', name: '地形營力', how: '世界屋脊、島弧、裂谷各是一種板塊邊界' },
  { code: '地Ci', name: '全球化', how: '夜晚燈光圖層看人口和都市聚集在哪裡' },
];

export const regionById = (id: string) => REGIONS.find((r) => r.id === id);
export const sitesOf = (id: string) => SITES.filter((s) => s.region === id);
