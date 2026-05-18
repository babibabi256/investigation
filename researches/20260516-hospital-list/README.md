# 病院リスト調査

調査日: 2026-05-16

## 入力

病院の住所、都道府県、名称などを取得してリストを作る。可能であれば、事務長など決裁に関わる人たちのデータも取得可否を測る。

## 優先度

- P1: 病院名、住所、都道府県、電話番号、WebサイトURL、取得元URLのリスト化
- P2: 事務長、院長、理事長、事務部長、総務、購買、調達などの取得可否と期待取得率の測定

## 調査結果のサマリ

- 第1候補: 全日本病院協会（AJHA）の都道府県別 会員URL一覧。静的HTMLでrequestsのみで取得可。47県で約2,500件規模。
- 第2候補: 厚労省「医療情報ネット（ナビイ）」。全国網羅で約8,000件規模だがJS描画で Playwright 必須、出所明記が義務。
- 非推奨: 病院情報局（hospia.jp）。利用規約で私的利用外を禁止。

詳細は report.md / sites.md / terms.md / feasibility.md を参照。

## ローカル実行

```bash
cd researches/20260516-hospital-list/scraper
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py --config config.json --output ../output/hospitals.csv --feasibility ../output/feasibility.csv
```

`config.json` は AJHA 東京都ページを `mode: "list_only"` で読む設定で初期化済み。

- 他都道府県を追加するには `sources[].list_urls` に
  `https://www.ajha.or.jp/search/url/{県英字}_url.html` を並べ、`prefecture` を差し替える。
- 全国対応の AJHA URL 命名規則:
  hokkaido, aomori, iwate, akita, miyagi, yamagata, fukushima,
  ibaraki, tochigi, gunma, saitama, chiba, tokyo, kanagawa,
  niigata, toyama, ishikawa, fukui, yamanashi, nagano, gifu, sizuoka, aichi,
  mie, shiga, kyoto, osaka, hyogo, nara, wakayama,
  tottori, shimane, okayama, hiroshima, yamaguchi,
  tokushima, kagawa, ehime, kochi,
  fukuoka, saga, nagasaki, kumamoto, oita, miyazaki, kagoshima, okinawa
- `mode` の選択肢:
  - `list_only`: 一覧ページの行から name + website_url を直接取り出す（AJHA向け）
  - `follow_links`: 一覧ページからリンクを辿って各詳細ページから抽出する（一般的なディレクトリ向け）

## オフライン検証

ネットワークを叩かずに selector が壊れていないかを確認できる:

```bash
cd scraper
python3 tests/test_list_only.py
```

実データ抜粋（typo URL 含む）に対し、必要な6行が拾え、`http://www.matsuihsp/or.jp` のような typo は `p1_status=missing:website_url` で弾かれることを assert する。
