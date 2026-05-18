# hotel

## 調査目的
全国のホテルリスト（名称・住所・電話・URL）と、可能なら総支配人/施設長等の決裁者情報。

## スコープ
- 対象: ホテル（旅館は別 topic）
- 地域: 全国
- 必須項目: name, prefecture, address, source_url
- 任意項目: phone, website_url, decision_maker(支配人/総支配人)
- 利用前提: 業務利用

## 候補CSV
`candidates.csv` — 日本ホテル協会(229軒), ANHA(area1-6), 大阪府ホテル協同組合, e-Gov国際観光ホテル整備法登録一覧, e-Stat宿泊統計など14件。

## 実行履歴

| 日付 | session_id | 結果 |
|---|---|---|
| 2026-05-17 | `20260517T232417-86a802` | ready=true, 9候補評価, primary=0, secondary=5, exclude=2 (じゃらん/楽天) |

## 既知のリスク・補足
- じゃらん(www.jalan.net): 利用規約により業務スクレイピング不可 → exclude
- 楽天トラベル(travel.rakuten.co.jp): ロボット禁止規約 → exclude (API利用が公式推奨)
- 日本ホテル協会の構造はul/li中心。tableベースのextractではrows_count取れず → extract改善余地あり
