# cinema

## 調査目的
全国の映画館リスト。可能なら支配人/館主等の決裁者情報。

## スコープ
- 対象: 映画館（シネコン+単館）
- 地域: 全国
- 必須項目: name, prefecture, address, source_url

## 候補CSV
`candidates.csv` — 全国興行生活衛生同業組合連合会(zenkoren.or.jp), 日本映画製作者連盟(eiren.org), eiga.com 等11件。

## 実行履歴
未実行。

## 既知のリスク・補足
- eiga.com の theater 一覧が網羅性最大級（民間ポータル、規約要確認）
- シネコン本部サイト（TOHO/イオン/ユナイテッド等）は別軸で取得可
