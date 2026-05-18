# research-agent

ローカル実行型リサーチエージェント（MVP）。

AIエージェントは **候補リンク探索・調査設計・判断** を担当します。
HTML取得、抽出、件数推定、サンプル抽出、レポート生成はローカルPython workerが実行します。

目的は、AIに候補リンクや情報源をたくさん調べさせつつ、トークンを食うHTML処理をローカルに逃がすことです。

## セットアップ

```bash
cd research-agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 動作確認

## 標準実行

通常は `tools/run_topic.py` を使います。実行はすべてあなたのローカルPC上で行われます。

```bash
python tools/run_topic.py "病院リスト" --candidates projects/medical/hospital/candidates.csv
```

候補CSVは調査依頼ジャンルごとに `projects/<group>/<topic>/candidates.csv` に整理されています。
詳細は [`projects/README.md`](projects/README.md) を参照。

`--candidates` を省略した場合は従来通り `candidates/<topic>.csv` も探しますが、新規 topic は `projects/` 配下に作成してください。

```bash
python tools/run_topic.py "ホテル"
```

候補CSVがない場合:

```text
candidates/ホテル.csv を作成
URLを編集してから再実行
```

候補CSVがある場合:

```text
fetch -> extract -> summarize -> estimate -> report
```

をまとめて実行します。

## AIに頼むこと

AIには、実行そのものではなく、次を頼むのが基本です。

- このテーマで見るべき候補リンクを探して
- 全国団体だけでなく都道府県団体・地域団体も探して
- `projects/<group>/<topic>/candidates.csv` を作って
- reportを見て候補不足や抽出不足を判断して
- workerの抽出ロジックを改善して

詳しい役割分担は [docs/agent_local_split.md](/Users/jotaro/pro/github-prctice/investigation/research-agent/docs/agent_local_split.md) を参照してください。

低レベルに直接使う場合は `tools/evaluate.py` です。

```bash
# 病院リスト候補をまとめて評価し、レポートまで作る
python tools/evaluate.py \
  --topic "病院リスト" \
  --candidates projects/medical/hospital/candidates.csv \
  --report \
  --out /tmp/hospital_eval.json
```

結果確認:

```bash
cat /tmp/hospital_eval.json
```

`report_path` に出たMarkdownが人間向けレポートです。各候補の小さいJSONは `outputs/evaluations/<session_id>/` に保存されます。

このコマンドで実行されること:

| 処理 | 内容 |
|---|---|
| 候補サイト探索 | `candidates/hospital.csv` に入っている全国団体・都道府県協会・地区別ページを評価 |
| 抽出 | 各URLから項目検出、最大5件のサンプル抽出 |
| 要約 | Claudeが読む小さいJSONへ圧縮 |
| 件数推定 | テーブル行数、県別リンク、件数表示などから推定 |
| レポート | `reports/<session_id>.md` に候補評価とサンプルを出力 |

レポートに必ず出るもの:

| セクション | 目的 |
|---|---|
| 取得件数見込み | primary候補と採用候補全体で何件くらい取れそうかを見る |
| 調査品質チェック | 候補数、分散型候補、primary、件数推定、サンプルの不足を検知する |
| 候補サイト評価 | URLごとの密度、件数、推定方法、riskを見る |
| サンプル抽出 | 各候補で最大5件の抽出例を見る |

候補URLを増やす場合は `projects/medical/hospital/candidates.csv` に行を追加します。

```csv
category,url
地方協会（都道府県/市町村）,https://example.com/member-list
```

初期状態では、動作確認用の3件ではなく、AJHA、日本病院会、神奈川県病院協会の地区別ページ、大阪府病院協会、愛知県病院協会を含めて比較します。

病院以外の案件では、まずテンプレートをコピーします。

```bash
cp -r projects/_template projects/<group>/<topic>
# candidates.csv と README.md を編集（5件以上のURL、カテゴリ網羅）
```

その後、`category,url` を案件に合わせて5件以上に編集してください。

または、`run_topic.py` にテーマ名を渡すとテンプレートCSVを自動作成できます。

単発URLだけ評価する場合:

```bash
python tools/evaluate.py \
  --url "https://k-ha.or.jp/member_hospital/" \
  --category "地方協会（都道府県/市町村）" \
  --out /tmp/kha_eval.json
```

以下は分解して確認したい場合の手順です。

```bash
# 1. セッション開始
python tools/session.py init --topic "病院リスト" --out /tmp/init.json

# 2. URL 取得
python tools/fetch.py --url "https://www.ajha.or.jp/search/url/tokyo_url.html" --out /tmp/f.json

# 3. 抽出
python tools/extract.py --in /tmp/f.json --out /tmp/e.json

# 4. 要約（Claude が読む唯一のJSON）
python tools/summarize.py --in /tmp/e.json --fetch /tmp/f.json --category "業界団体（全国）" --out /tmp/s.json

# 5. 件数推定
python tools/estimate.py --in /tmp/e.json --fetch /tmp/f.json --out /tmp/est.json

# 6. 正規化
python tools/normalize.py phone "(03)1234-5678"
python tools/normalize.py schema --out /tmp/schema.json
```

## ディレクトリの役割

| パス | 役割 |
|---|---|
| `tools/*.py` | Python worker（CLIで動く） |
| `schemas/` | JSON/YAML 契約（summary, site_profile, exploration_tree） |
| `cache/html/` | HTML原本（claudeは読まない） |
| `cache/main/` | boilerplate除去済みHTML（extractが読む） |
| `cache/meta/` | fetchメタデータ |
| `site_profiles/<domain>.yaml` | 累積される再利用知識 |
| `sessions/<id>/` | セッション状態とsummary |
| `reports/<id>.md` | 最終成果物（人間が読む） |
| `outputs/*.csv` | データ納品物 |

## トークン節約のキー

1. すべての worker は `--out FILE.json` でファイルに書く（stdoutにはパスのみ）
2. Claude が読むのは `summarize.py` の出力 = `schemas/summary.json` 形式の小JSONだけ
3. HTML本体は `cache/` にとどまり、Claudeの context には入らない
4. レポートは worker（`report.py`）が生成。Claudeは内容を再生成しない

## 拡張ポイント

- `tools/fetch.py --js` を Playwright 実装に差し替える
- `tools/extract.py` に PDF/CSV 対応を追加
- `tools/normalize.py` に法人名/住所の表記揺れ統一を追加
- `tools/report.py` のテンプレを案件別に切り替え
