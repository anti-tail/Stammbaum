# Stammbaum

[English](#english) | **日本語**

歴史言語学の新着論文を、語族やテーマごとに Discord のチャンネルへ振り分けて流す bot です。
GitHub Actions で1日1回動くので、サーバーの管理も費用も要りません。

取得元

- **OpenAlex**：世界中の雑誌論文と論文集の章
- **J-STAGE**：国内の言語学誌（『歴史言語学』『言語研究』『音声研究』『日本語の研究』など）
- **arXiv**：計量・系統の方法論のプレプリント

## チャンネル

語族の区分と名前は Glottolog に合わせています。Webhook を登録したチャンネルだけが動き、登録していないものは飛ばされます。必要なものだけ選んでください。

| id | 名前 |
|---|---|
| `journals` | 歴史言語学の主要誌（Diachronica、Journal of Historical Linguistics、Language Dynamics and Change、Journal of Historical Syntax、Journal of Language Relationship、Transactions of the Philological Society、Journal of Historical Sociolinguistics、『歴史言語学』の全論文と、一般言語学誌の歴史的な論文） |
| `indo-european` | 印欧語族 |
| `uralic` | ウラル語族 |
| `turkic-mongolic-tungusic` | テュルク・モンゴル・ツングース語族 |
| `japonic` | 日琉語族 |
| `koreanic` | 朝鮮語族 |
| `northeast-asia` | アイヌ語・ニヴフ語と北東アジアの諸語 |
| `sino-tibetan` | シナ・チベット語族 |
| `mainland-southeast-asia` | オーストロアジア・タイ・カダイ・ミャオ・ヤオ語族 |
| `austronesian` | オーストロネシア語族 |
| `papua-australia` | パプア・オーストラリアの諸語族 |
| `afroasiatic` | アフロ・アジア語族 |
| `africa` | アフリカの諸語族（アフロ・アジア語族以外） |
| `americas` | 南北アメリカの諸語族 |
| `other-families` | コーカサス・ドラヴィダ・孤立した言語・古代語 |
| `long-range` | 大語族仮説と遠い系統関係 |
| `methods` | 計量・系統の方法論 |
| `sound-change` | 音変化・音韻史・アクセント史 |
| `grammatical-change` | 文法化・形態統語の変化 |
| `semantic-change` | 意味変化・語彙史・語源 |
| `contact` | 言語接触・借用 |
| `prehistory` | 言語先史（言語と考古・遺伝） |

語族のチャンネルは、おおむね次の4つを合わせて拾います。

1. 語族・語派・古い段階の名前で引き、OpenAlex の主題分類が歴史言語学のものに限ったもの
2. 語族名や現代語の名前と、歴史言語学の語（etymology、diachronic、proto など）を組み合わせて引いたもの
3. その語族の専門誌の全論文、または専門誌の中の歴史的な論文
4. J-STAGE の言語学誌の論文（日琉・朝鮮・北東アジア・シナ＝チベット）

## 準備（15分ほど）

1. **このリポジトリをもとに自分のリポジトリを作る**
   フォークするか、ファイルを新しいリポジトリにコピーします。非公開のリポジトリでも Actions の無料枠に収まります。フォークした場合は、Actions タブでワークフローを有効にしてください。
2. **使うチャンネルごとに Discord の Webhook を作る**
   チャンネルの設定 → 連携サービス → ウェブフック → 新しいウェブフック、と進み、URL をコピーします。
3. **OpenAlex の API キーを取る**
   openalex.org で無料アカウントを作り、openalex.org/settings/api のキーをコピーします。1日の無料枠で足ります。
4. **Secret を2つ登録する**（Settings → Secrets and variables → Actions）
   - `OPENALEX_API_KEY`：手順3のキー
   - `DISCORD_WEBHOOKS`：チャンネルの id と Webhook URL の対応

     ```json
     {
       "journals": "https://discord.com/api/webhooks/…",
       "japonic": "https://discord.com/api/webhooks/…",
       "sound-change": "https://discord.com/api/webhooks/…"
     }
     ```

5. **一度手動で動かす**
   Actions → Stammbaum → Run workflow を押します。1回目は各チャンネルに案内文と最新の5件だけが流れ、それより前の論文は既読として記録されます。以後は毎朝 7:17 に、新しく出た論文だけが流れます。

## 投稿せずに結果を確かめる

Run workflow を押すときに「投稿せずに結果をログに出すだけにする」にチェックを入れると、各チャンネルにどんな論文が流れるかがログに出ます。既読の記録は変わりません。検索式を変えたあとの確認に使ってください。

検索式や雑誌を一から選び直したいときは、Actions の「検索式の下見」を使います。`tools/probe.yaml` に書いた検索式ごとに、件数・掲載の多い雑誌・主題分類・最近の題名が出ます。雑誌名や ISSN を書けば、OpenAlex 上のどの雑誌に当たるかも確かめられます。

## 設定（config.yaml）

- `settings.lookback_days`：毎回どれだけ前の論文まで見るか。投稿済みのものは除かれます
- `settings.max_posts_per_run`：1回の実行で1チャンネルに流す上限
- `settings.terms`：検索式の部品。検索式の中に `${hist}` のように書くと置き換わります
- `settings.exclude`：どのチャンネルでも流さない論文（題名か抄録に当たる正規表現）
- `channels[].exclude`：そのチャンネルだけで流さない論文

OpenAlex の取得元

- `search:`：題名と抄録を検索します。`in: title` を付けると題名だけを検索します
- `title:`：題名にかける追加の条件
- `filter:`：OpenAlex の絞り込み。`${linguistics}`（言語学の分野に限り、語学教育・翻訳などを除く）と `${histling}`（主題分類が歴史言語学のものに限る）を用意しています
- `journals:`：雑誌名か ISSN の一覧。`search:` と組み合わせると、その雑誌の中だけを検索します

J-STAGE の取得元

- `queries:`：検索条件の一覧。`{text: 日琉祖語}`（全文）、`{article: アイヌ語}`（題名）、`{cdjournal: hlj}`（誌コード）などを書きます
- `only_venues:`：この一覧にある雑誌の論文だけを流します

### OpenAlex の検索で気をつけること

下見で次のことがわかっています。

- 語幹で照合されるので、grammaticalization と grammatical、Koreanic と Korean、Japonic と Japan は区別されません
- `areal` のように検索で無視される語があります。`"areal linguistics"` と書くと linguistics だけの検索になり、言語学の論文がすべて当たってしまいます
- 引用符で囲んだ語句は、ほかの場合はおおむね語句として扱われます

## 補足

- 投稿済みの論文は `state/seen.json` に記録され、実行のたびに自動でコミットされます
- 取得元の1つが失敗しても、ほかはそのまま続きます。失敗があると実行が失敗の表示になり、GitHub からメールが届きます
- 長いあいだ動きのないリポジトリでは、GitHub が定期実行を止めることがあります。止まっていたら Actions タブから有効に戻してください

## ライセンス

MIT

---

## English

A Discord bot that posts new papers in historical linguistics, sorted into channels by language family (following Glottolog) and by theme. It runs once a day on GitHub Actions, so there is no server to keep up and nothing to pay for.

Sources: OpenAlex (journals and book chapters worldwide), J-STAGE (Japanese linguistics journals) and arXiv (computational methods).

Channels: leading journals, 15 language-family channels (Indo-European, Uralic, Turkic–Mongolic–Tungusic, Japonic, Koreanic, Ainu/Nivkh and Northeast Asia, Sino-Tibetan, mainland Southeast Asia, Austronesian, Papua–Australia, Afroasiatic, other African families, the Americas, Caucasus/Dravidian/isolates/ancient languages, long-range proposals) and 6 themes (methods, sound change, grammatical change, semantic change and etymology, contact, linguistic prehistory). Only channels with a registered webhook are run.

### Setup

1. Fork this repository or copy it into a new one (private repositories stay within the free Actions quota). Enable workflows on the Actions tab if you forked.
2. Create a Discord webhook for each channel you want.
3. Get a free OpenAlex API key at openalex.org/settings/api.
4. Add repository secrets `OPENALEX_API_KEY` and `DISCORD_WEBHOOKS` (a JSON object mapping channel ids in `config.yaml` to webhook URLs).
5. Run the workflow once by hand (Actions → Stammbaum → Run workflow). The first run posts a notice and the five newest papers per channel; after that it posts only new papers every day at 22:17 UTC.

Tick “dry run” when starting the workflow to see what each channel would receive without posting. The “検索式の下見” (probe) workflow prints counts, top venues, topics and recent titles for queries listed in `tools/probe.yaml`.

### OpenAlex search pitfalls

Matching is stemmed (grammaticalization = grammatical, Koreanic = Korean, Japonic = Japan), and some words such as *areal* are ignored, so `"areal linguistics"` matches every title containing *linguistics*. Quoted phrases otherwise behave as phrases.

### License

MIT
