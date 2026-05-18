# Investigation Project

Web調査・取得可否調査・スクレイピング feasibility 調査を、再利用しやすい形で管理するためのプロジェクトです。

このリポジトリでは、常に [CLAUDE.md](/Users/jotaro/pro/github-prctice/investigation/CLAUDE.md) の調査フローを優先します。

## 使い方

新しい調査案件を作る:

```bash
python scripts/new_research.py "飲食店一覧"
```

作成される主なファイル:

```text
researches/YYYYMMDD-topic/
  report.md
  sites.md
  terms.md
  samples.csv
  feasibility.md
```

## ディレクトリ構成

```text
.
├── CLAUDE.md
├── README.md
├── researches/              # 案件ごとの調査結果
├── templates/               # CLAUDE.md準拠の調査テンプレート
├── data/                    # 共通の中間データや手元検証データ
├── scripts/                 # 調査補助スクリプト
└── docs/                    # 運用メモ・判断基準
```

## 運用ルール

- `/research` が来たら、[CLAUDE.md](/Users/jotaro/pro/github-prctice/investigation/CLAUDE.md) の調査フローに従う
- 大元の要件は [CLAUDE.md](/Users/jotaro/pro/github-prctice/investigation/CLAUDE.md) とし、案件固有の優先度は [docs/requirements.md](/Users/jotaro/pro/github-prctice/investigation/docs/requirements.md) で補足する
- 実際の探索順、打ち切り基準、トークン節約は [docs/research-ops.md](/Users/jotaro/pro/github-prctice/investigation/docs/research-ops.md) に従う
- 優先度1は、対象リストを作るための基本項目取得を必ず評価する
- 優先度2は、決裁者・責任者など追加要望がどれくらい取得できるかを測定する
- 複数サイト候補を比較する
- サンプルデータは5件以上を目標に整理する
- 技術的可否と規約面のリスクを分けて評価する
- 不明点は「要追加調査」と明記する
- 最終的にCSV化しやすい構造へ正規化する

## 優先度の考え方

| 優先度 | 目的 | 例 |
|---|---|---|
| P1 | 一覧化に必要な基本情報を取得する | 名称、住所、都道府県、電話番号、WebサイトURL |
| P2 | 追加要望の取得可否と期待件数を測る | 決裁者、責任者、担当部署、メール |

調査では、P1を実装可能性の主軸に置き、P2は「取れる／一部取れる／難しい」と「期待取得率」を分けて評価します。
