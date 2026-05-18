# 候補評価テンプレート

各候補の `summarize.py` 出力（summary.json）を読み終わったら、
以下のルーブリックで verdict を決める。

## verdict 判定表

| 条件 | verdict | 備考 |
|---|---|---|
| scraping_possible=yes かつ list_density=rich かつ risk_level=low | `primary` | 第1候補 |
| scraping_possible=yes かつ list_density=name_only かつ risk_level=low | `secondary` | 補完候補 |
| scraping_possible=conditional または requires_js=true | `fallback` | Playwright実装時に検討 |
| scraping_possible=no または risk_level=high | `exclude` | 採用不可（理由を notes に） |
| 判定保留 | `pending` | あとで再評価 |

## ルール

- verdict は `session.py status --verdict V` で必ず記録する
- summary.notes は400字以内。冗長化禁止
- 件数評価では `estimated_records` と `estimate_method` を必ず確認する
- `estimated_records=null` の候補が多い場合は、候補CSV追加またはextract改善が必要
- レポートには候補ごとの5件サンプルが必要。サンプルが空なら完了扱いにしない
- 同一カテゴリで primary が2件以上見つかったら、評価軸（件数 / 密度 / リスク）で1位を選ぶ
- 「迷ったら secondary」で OK。後で report で再整理する

## site_profile 更新タイミング

- primary / secondary に確定したサイトは、`site_profiles/<domain>.yaml` を Edit/Write
- 同一ドメイン内に複数 source（県別ページ等）がある場合は `sources:` リストに append
