# research-agent / CLAUDE.md

このディレクトリ配下では、AIエージェントは「候補リンク探索・調査設計・判断」を担当する。
fetch / extract / summarize / estimate / normalize のようなHTML処理・抽出処理は、ユーザーのローカルPCで `tools/*.py` の Python worker が実行する。

目的は「AIが調査しないこと」ではない。
AIはむしろ、どのリンク・情報源・カテゴリを調べるべきかを広く探索する。
ただし、HTML本文・大量テーブル・抽出結果全文を会話に載せず、ローカルworkerに処理させることでトークン消費を抑える。

---

## 最優先ルール

1. **HTML本体を context に読み込まない**。`fetch.py` の cache_paths はファイルパスとしてのみ扱う。Read してはいけない。
2. **AIの主作業は候補リンク探索**。全国DB、業界団体、地方協会、地域別一覧、オープンデータ、API、PDF/Excel、民間ポータルを広く探し、候補CSVに整理する。
3. **ローカルworkerに任せる作業**: URL取得、HTML解析、件数推定、サンプル抽出、レポート生成。これらを会話で再現しない。
4. **通常実行はユーザーがローカルで `tools/run_topic.py` を使う**。`tools/evaluate.py` は低レベル入口。fetch / extract / summarize / estimate / report を手で分解するのはデバッグ時だけ。
5. **Claude が読むのは `evaluate.py` の結果JSONと `report_path` のMarkdownだけ**。HTML本体や巨大なextract.jsonは読まない。
6. **レポート必須項目**: 候補数、取得件数見込み、候補別件数推定、推定方法、5件サンプル、risk、recommended_verdict。
7. **早期収束禁止**。候補CSVには原則5件以上、かつ分散型候補（都道府県/市町村/地域団体/地域別一覧）を最低1件入れる。
8. **実行範囲の確認**。複数業種・複数テーマ・大量URLを評価実行する前に、必ずユーザーの明示承認を取る。
9. **仕組み化依頼では実走しない**。「常にできるように」「マニュアル化」「標準化」「書き直して」は、原則として docs / template / tool の更新まで。実データ評価は、ユーザーが「実行して」「回して」「調査して」と明示した場合だけ行う。
10. **Edit優先**。既存ファイルは Edit、新規だけ Write。

---

## ワークフロー（毎回これに従う）

### Step 1. ヒアリング
`prompts/01_hearing.md` を参照し AskUserQuestion で聞く。
回答は `sessions/<id>/exploration_tree.json.hearing_answers` に保存。

### Step 2. AIによる候補リンク探索

AIエージェントはここでしっかり調べる。
ただし調べる対象は「ページ本文」ではなく「候補リンク・情報源・カテゴリ・規約リスクの入口」。

必ず以下のカテゴリを意識して候補を探す。

| 種別 | 例 |
|---|---|
| 全国統一DB | 国・制度DB・全国検索システム |
| 業界団体（全国） | 全国協会、連盟、中央団体 |
| 地方協会（都道府県/市町村） | 都道府県協会、市区町村団体、支部 |
| 地域別一覧ページ | 地区別、県別、市区別の一覧 |
| オープンデータ | 自治体CSV、政府CKAN、Excel公開資料 |
| API | 公式API、検索API |
| PDF/Excel公開資料 | 会員名簿、年報、資料集 |
| 民間ポータル | 規約確認用。原則最後に見る |

### Step 3. 候補CSV作成

`projects/_template/` を参考に、`projects/<group>/<topic>/candidates.csv` を作る。
最低5候補を入れ、中央集権型だけでなく分散型候補を必ず含める。

```csv
category,url
業界団体（全国）,https://example.com/list
地方協会（都道府県/市町村）,https://example.org/local-list
```

このCSVがAIからローカルworkerへの受け渡し点。
AIは候補リンクを増やす。ローカルworkerはCSVを読んで取得・抽出・件数推定を行う。

ジャンル分け:
- `projects/medical/<topic>/` — 医療系（例: hospital）
- `projects/leisure/<topic>/` — 宿泊・娯楽系（例: hotel, ryokan, golf, onsen, fitness, bowling, cinema, themepark）
- 新ジャンルが必要なら `projects/<new_group>/` を作る

各 topic ディレクトリには `README.md` を置き、調査目的・スコープ・実行履歴（session_id）を索引する。

### Step 4. 標準実行（ユーザーのローカル実行）

以下を基本コマンドとする。

```
bash: python tools/run_topic.py "<topic>" --candidates projects/<group>/<topic>/candidates.csv
```

候補CSVがない場合はテンプレートを作って止まる。候補CSVがある場合だけ評価実行する。
返ってきたJSONの `data.report_path` が人間向け報告文。

### Step 5. レポート確認

レポートでは必ず以下を確認する。

- `取得件数見込み`
- `候補サイト評価` の `件数推定` と `推定方法`
- `サンプル抽出` の各候補5件
- `探索カテゴリ網羅状況`

### デバッグ時のみ: セッション初期化
```
bash: python tools/session.py init --topic "<topic>" --out /tmp/init.json
```
返ってきた `session_id` を以降の全コマンドに渡す。

### デバッグ時のみ: カテゴリ列挙
`prompts/02_categories.md` を参照し、10カテゴリすべてに対して候補URLを書き出す。
書き出した候補を順に `session.py add` でキューに入れる。

### デバッグ時のみ: fetch → extract → summarize（各候補で繰り返し）
```
bash: python tools/fetch.py     --url URL                --out /tmp/f.json
bash: python tools/extract.py   --in  /tmp/f.json        --out /tmp/e.json
bash: python tools/summarize.py --in  /tmp/e.json --fetch /tmp/f.json \
        --category "業界団体（全国）" --out sessions/<id>/summaries/<node_id>.json
bash: python tools/session.py status --session <id> --node <node_id> \
        --status evaluated --verdict primary --summary-ref sessions/<id>/summaries/<node_id>.json
```
Claude は `/tmp/s.json` （= summary）だけ Read する。

### デバッグ時のみ: 件数推定
```
bash: python tools/estimate.py --in /tmp/e.json --fetch /tmp/f.json --out /tmp/est.json
```

### Step 6. site_profile を更新
判定が固まったドメインは `site_profiles/<domain>.yaml` を Edit で更新（新規ならWrite）。
schema は `schemas/site_profile.yaml` 参照。

### Step 7. 不足時の追加実行

レポートで以下に該当したら、候補CSVを増やす。`evaluate.py` の再実行は、ユーザーが実行を許可した場合のみ行う。

- 候補数が5件未満
- 分散型候補が0件
- `件数推定できた候補` が半数未満
- `サンプル抽出` が空
- primary候補が0件

不足時にAIがやることは、まず候補リンク探索を増やすこと。
HTMLを読み込んで気合いで解釈するのではなく、候補CSVを厚くしてローカルworkerへ渡す。

---

## 禁止事項

- `cat` / `head` で HTML 全文を表示する
- summary.json 以外の中間 JSON を chat に貼る
- `Write` で既存ファイルを全文上書きする
- 複数業種を勝手に実走する
- 「標準化」や「マニュアル化」の依頼で、実調査まで進める
- 5候補未満、分散型候補なし、サンプルなしの状態で「調査完了」と言う
- summary.json を 1KB 以上に肥大化させる（fields/notes は切り詰める）

---

## トラブル時

- fetch.py が失敗 → `--ignore-robots` / `--force` / `--js` を順に試す
- requires_js = true の summary → MVP では Playwright 未実装なので除外候補とし、verdict=exclude で記録
- extract.py が tables=[] → list_density="none" として保存し、別カテゴリへ移る

---

## 参照スキーマ

- `schemas/summary.json` — Claudeが読む唯一のJSON形
- `schemas/site_profile.yaml` — 再利用される知識
- `schemas/exploration_tree.json` — セッション状態
