# projects/

調査依頼ごとにディレクトリを分けて管理する場所。

## 構成

| ジャンル | パス | 含まれる topic |
|---|---|---|
| 医療 | `medical/` | hospital |
| 宿泊・娯楽 | `leisure/` | hotel, ryokan, golf, onsen, fitness, bowling, cinema, themepark |
| テンプレ | `_template/` | 新規 topic 立ち上げ用の雛形 |

## 1 topic の中身

```
projects/<group>/<topic>/
├── candidates.csv   ← 評価対象URL（最低5件、分散型1件以上）
└── README.md        ← この調査の目的・スコープ・session_id索引
```

## 新規 topic 追加手順

```bash
cp -r projects/_template projects/<group>/<topic>
# candidates.csv を編集（最低5件・カテゴリ網羅）
# README.md を編集（目的・スコープを記入）
python tools/run_topic.py "<topic>" --candidates projects/<group>/<topic>/candidates.csv
```

## 共有資源（projects/ の外）

| パス | 役割 | 単位 |
|---|---|---|
| `tools/` | ローカルworker | 全プロジェクト共通 |
| `schemas/` | JSON/YAML契約 | 全プロジェクト共通 |
| `site_profiles/<domain>.yaml` | ドメインごとの規約・selector知識 | URLドメイン単位（複数topicで再利用） |
| `cache/` | URL単位のHTMLキャッシュ | URL単位（複数topicで再利用） |
| `reports/<session_id>.md` | 実行レポート | session単位 |
| `sessions/<session_id>/` | セッション状態 | session単位 |
| `outputs/` | CSV納品物 | session単位 |

> session_id ベースのファイルは flat なまま。各 topic の README.md で session_id を索引化することで紐付けます。
