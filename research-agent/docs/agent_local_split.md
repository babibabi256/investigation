# AIエージェントとローカルworkerの役割分担

## 目的

トークン消費を減らしながら、AIエージェントには候補リンク探索と判断をたくさんやらせる。

AIがHTML本文や巨大な表を読むとトークンを大量消費する。そこで、取得・抽出・件数推定・サンプル抽出はローカルPythonに任せる。

## 役割分担

| 役割 | 担当 | 内容 |
|---|---|---|
| 候補リンク探索 | AI | どのサイト・団体・DB・地域ページを見るべきかを広く探す |
| 候補CSV作成 | AI | `candidates/<topic>.csv` に category,url を整理する |
| 規約入口の把握 | AI | 利用規約・robots・API有無などの入口URLを探す |
| HTML取得 | ローカル | `fetch.py` が取得し、cacheに保存する |
| 構造抽出 | ローカル | `extract.py` が項目・サンプル・件数ヒントを抽出する |
| 要約 | ローカル | `summarize.py` がAI向けの小さいJSONに圧縮する |
| 件数推定 | ローカル | `estimate.py` / `extract.py` が件数見込みを出す |
| レポート生成 | ローカル | `report.py` がMarkdownを生成する |
| 改善判断 | AI | reportを見て、候補追加・除外・抽出改善を判断する |

## 基本フロー

1. AIが候補リンクを調べる
2. AIが `candidates/<topic>.csv` を作る
3. ユーザーがローカルで実行する

```bash
python tools/run_topic.py "<topic>" --candidates candidates/<topic>.csv
```

4. AIは `report_path` のMarkdownだけを見て改善点を出す
5. 候補不足ならAIがCSVを増やす
6. 抽出不足ならAIがworkerを改善する

## AIがやってよいこと

- 候補サイトをWeb検索で探す
- 全国団体だけでなく都道府県団体・市区町村団体を探す
- API、オープンデータ、PDF、Excel公開資料を探す
- 利用規約やrobotsの入口を探す
- 候補CSVを編集する
- site_profileを更新する
- workerの抽出ロジックを改善する

## AIが避けること

- HTML全文を会話に貼る
- 大量の抽出結果を会話に貼る
- ローカルで回せる処理を会話内で再現する
- 明示依頼なしに複数テーマを実走する

## 成功条件

レポートに以下が出ていること。

- 候補数
- 分散型候補の有無
- 取得件数見込み
- 候補別の件数推定と推定方法
- 5件サンプル
- recommended_verdict
- risk
