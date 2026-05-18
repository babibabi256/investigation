# hospital

## 調査目的
全国の病院リスト（名称・住所・電話・URL）と、可能なら院長/事務長等の決裁者情報。

## スコープ
- 対象: 病院（診療所・歯科除く）
- 地域: 全国
- 必須項目: name, prefecture, address, source_url
- 任意項目: phone, website_url, decision_maker(院長/事務長), department
- 利用前提: 業務利用（規約遵守）

## 候補CSV
`candidates.csv` — 全日本病院協会、日本病院会、神奈川県病院協会(地区別11)、大阪府病院協会、愛知県病院協会など20件。

## 実行履歴

| 日付 | session_id | 結果 |
|---|---|---|
| 2026-05-17 | `20260517T131338-506fc7` | ready=true, 10候補評価, primary=2 (神奈川/横浜市), exclude=1 (hospia) |

参照レポート: `reports/20260517T131338-506fc7.md`

## 既知のリスク・補足
- 病院情報局(hospia.jp): 利用規約「私的利用範囲外禁止」→ exclude
- 厚労省ナビイ: JS描画でPlaywright必須
- 神奈川県病院協会(k-ha.or.jp): 住所+電話まで一覧で取れる第1候補
- P2「院長」取得率は5件サンプル時点で40%
