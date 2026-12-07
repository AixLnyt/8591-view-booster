# 8591 行動版 API 備忘

逆向 `m.8591.com.tw` 的結果整理。全部走行動版 `/v3/` 路徑，需行動版 UA。官方隨時可改，失效請開 issue。

- [通則](#通則)
- [商品頁（SSR）](#1-商品頁ssr讀取)
- [商品資訊（JSON）](#2-商品資訊json讀取)
- [瀏覽量 +1](#3-瀏覽量-1)
- [代理驗證](#4-代理驗證)
- [已確認失效的路徑](#5-已確認失效的路徑)
- [範例](#範例)
- [附錄：下單](#附錄下單選用)

## 通則

| 項目 | 值 |
|---|---|
| Base | `https://m.8591.com.tw` |
| User-Agent | `Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148` |
| 認證 | 讀取與瀏覽端點免認證；下單需 `Authorization: Bearer <JWT>` |
| 回應 | JSON，業務結果看 `code`，HTTP 狀態可能仍是 200 |

`aid` 是通路編號，`3005` 為行動版，頁面與下單都帶。商品頁少了它仍可讀，但格式可能不同。

`code` 對照：

| code | 意義 |
|---|---|
| 200 | 成功 |
| 4000 | 不能購買自己的商品 |
| 4004 | 商品不存在或參數錯誤 |
| 401 | Token 無效或過期 |

判斷成功一律看 `code == 200`，不要只看 HTTP 狀態。

## 1. 商品頁（SSR，讀取）

    GET /v3/mall/detail/<mall_id>?aid=3005

回傳 HTML，計數值藏在 `__NUXT_DATA__` 的 JSON 裡。Nuxt 3 的 payload 是扁平陣列加索引物件：

    [...,{"hit_count":179,"sell_count":180,"web_views":181,"mobile_views":182,...},11290,166,9603,1687,...]

- 物件裡的值是**陣列索引**，不是數字本身。
- 真正的值緊接在該物件 `}` 之後，順序與鍵一致。
- 驗證條件 `hit_count == web_views + mobile_views`，不成立就是位移抓錯了。
- 只讀不消耗 IP，可高頻輪詢。

## 2. 商品資訊（JSON，讀取）

    GET /v3/api/mall/detail?mall_id=<id>

    {"code":200,"data":{"mall_info":{"page_view":"1.1萬","ware_image":"...","game_server":"..."}}}

- `page_view` 五位數以上會被格式化為「1.1萬」，需自行換算；要原值走第 1 節。
- `ware_image`、`game_server` 供介面顯示。
- 同樣唯讀，適合拿來驗代理。

## 3. 瀏覽量 +1

    GET /v3/api/mall/browse?mall_id=<id>&_=<random>

    {"code":200,"message":"操作成功","data":null}

- 每個 `code:200` 就是 +1。
- `&_=` cache buster 必帶，否則被快取吃掉。
- 去重維度為 (IP, mall_id)：同一 IP 對同一商品只算一次，換商品重新計算。
- 伺服器端寫入有數秒到數十秒延遲，且可能分批，命中數與實際漲幅短期會對不上。
- 實測 372 條代理 → 33 個 200 → 計數器 3664 → 3697，誤差 0。

## 4. 代理驗證

用 `/v3/api/mall/detail` 回 200 當作可用判準，不要用 ipify 之類的 IP 回顯服務——那只能證明代理出得了網，證明不了它能做 HTTPS CONNECT。

驗證本身不消耗額度，detail 是唯讀端點。若改用 browse 打在目標商品上驗證，那一次就直接吃掉這條代理對該商品的扣打，兩者不能混用。

## 5. 已確認失效的路徑

| 路徑 | 現象 |
|---|---|
| `/v3/api/mall/incr-views` | 回 200，但計數器不動 |
| `/v3/api/mall/incr-sell`、`incr-sells`、`sell`、`order`、`browse-sell` | 404 |
| `ajax.php?module=mall&action=incrSell` | 回 200，其實是 HTML 404 頁，誤判陷阱 |

## 範例

    import random, requests

    UA = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"}

    def bump(mall_id, proxy):
        """回傳 code；None 代表代理本身壞掉或回了非 JSON。"""
        url = f"https://m.8591.com.tw/v3/api/mall/browse?mall_id={mall_id}&_={random.random()}"
        p = {"http": f"http://{proxy}", "https": f"http://{proxy}"}
        try:
            r = requests.get(url, headers=UA, proxies=p, timeout=7)
        except requests.RequestException:
            return None
        try:
            return r.json().get("code")
        except ValueError:
            return None

    # 200 = 這次算成功，代理可回收再用於其他商品
    # None = 代理掛掉，標記冷卻

## 附錄：下單（選用）

    POST /v3/api/mall/buy
    Authorization: Bearer <JWT>
    Content-Type: application/json

    {"mall_id":2411717386,"aid":3005,"number":1}

- 數量欄位是 `number`，其餘 12 個候選名稱都回 `400 購買數量`。
- JWT 來源是 cookie `access_token`，值為 URL 編碼且帶 `Bearer%20` 前綴。
- 成功回 `{"code":200,...,"ware_id":N}`，`ware_id` 遞增。
- 建單**不會**動 `sell_count`，要交易完成才算。