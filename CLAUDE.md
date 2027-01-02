# island-geography（蓋婭・地理星球）

高中地理＋地球科學互動網站。首頁是一顆虛構的星球（四塊大陸、赤道中央海、十六種氣候、13 個對到 108 課綱的區域），
星球上的「家鄉島」就是原本那座程序生成的 3D 島嶼（本島＋火山離島），捲動導覽＋自由探索。

## 星球（三層：星球 → 區域 → 地點）
- `content/planet.ts`：區域、海洋、近景地點與課綱代碼。位置用經緯度，`on` 標出應該在陸地或海上
- `scripts/planet/gen.py`：產生星球（大陸、地形、簡化氣候、柯本分類、夜燈、雲），需要 numpy 與 Pillow。
  **不在建置時執行**，輸出 `public/planet/` 直接進 git；改了它要重跑並一起提交貼圖。它會順便檢查 `content/planet.ts` 每個點落在哪裡，印出「!!」的要修
- `public/planet/climate.bin`：360×180 氣候格點（格式寫在 gen.py），`lib/planet/climate.ts` 讀它算雨溫圖
- `lib/planet/globe.js`：星球 3D 引擎（命令式），`components/planet/PlanetApp.tsx` 透過 `createGlobe` 的 API 操作
- 網址：`/` 星球、`/region/[id]` 區域、`/island` 家鄉島導覽、`/explore/[zone]` 家鄉島各區（舊網址不變）
- `?q=high|low` 強制畫質，`?q=flat` 強制顯示沒有 WebGL 時的平面地圖
- 星球頁的樣式在 `app/planet.css`，全部包在 `.pl` 底下，不要和家鄉島的 `globals.css` 互相影響

## 家鄉島結構
- `lib/terrain/terrain.js`：地形產生演算法（純函式，建置腳本與瀏覽器共用）
- `scripts/build-terrain.mjs`：`prebuild`/`predev` 自動執行，輸出 `public/terrain/`（不進 git）
- `lib/world.js`：載入地形資料、計算地形特徵點（標記用字串鍵指向這裡）
- `lib/engine/`：three.js 引擎（命令式），React 只透過 `createEngine` 的 API 操作
- `content/zones.ts`：所有區域、標記、筆記文字。改內容只改這裡
- `store/island.ts`：zustand 狀態；`components/IslandApp.tsx` 負責把狀態同步給引擎
- `app/explore/[zone]`：每個區域有自己的網址

- `lib/engine/post.js`：後製（GTAO、光暈、移軸、調色）與天空穹頂；自訂 ShaderMaterial 必須輸出**線性**色彩（`pow(col,2.2)`），由 OutputPass 統一轉 sRGB
- 地形在建置時做水力侵蝕＋崩積（`erode()`，有遮罩避開河道與特殊地形；崩積把超過約 52° 的坡削緩）
- 地表貼圖 `public/tex/terrain-*.jpg` 由 Blender 烘焙（`scripts/blender/`：先 `node scripts/blender/export-for-blender.mjs` 輸出高度與顏色，再在 Blender 主控台執行 `bake_terrain.py`）。**改了地形演算法就要重烘**，否則貼圖會和地形錯位
- 網址加 `?debug=1` 顯示 FPS；`?speed=6` 加速模擬（測試用）
- 快照：分支 `snapshot-v1.0` 是視覺大改版前的版本

## 規則
- 介面文字一律繁體中文（臺灣用語）。
- 標記位置若依賴地形細節（河道、階崖等），在 `lib/world.js` 的 `features()` 計算，內容裡用字串鍵引用。
- 每次推送，GitHub Actions 會建置並用軟體 WebGL 逐區截圖（artifact: shots）。改 3D 後要看截圖與 `shots/console.txt`。
- 動畫函式放進 `ctx.live`，簽名 `(t, dt)`；曲線參數一律包成 0–1（`((u%1)+1)%1`）。

## 家鄉島第二版（`scripts/island2/`，分支 island-v2）
- 執行順序：`gen.py` → `gen_volcano.py` → `seams.py` → `blender_build.py`
- `seams.py` 負責所有陸地與空海的交界（海床合成一片、重疊區分界、河面降到海平面），最後會自我檢查，不合格會中止。**新增任何地形區塊都要經過它**
