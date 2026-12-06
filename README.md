# Stammbaum

**English** | [日本語](#日本語)

A Discord bot that posts new papers in historical linguistics, sorted into channels by language family or topic — like a Google Scholar Alert, but one branch of the family tree per channel.

It runs on GitHub Actions once a day, so there is no server to keep up and nothing to pay for.

Sources:

- **OpenAlex** — journal articles worldwide; searched with a query per channel, or by a list of journals
- **J-STAGE** — Japanese journals, searched with Japanese keywords
- **arXiv** — preprints (useful for computational and phylogenetic methods)

The default `config.yaml` has channels for leading journals (Diachronica, Journal of Historical Linguistics, …), Indo-European, Japonic and Koreanic, Turkic–Mongolic–Tungusic–Nivkh–Ainu, Sinitic and Sino-Tibetan, and computational methods. Edit it freely; nothing in the code is specific to historical linguistics.

## Setup (about 15 minutes)

1. **Create a repository from this one.** Fork it, or copy the files into a new repository. Private repositories work too and stay within the free Actions quota.
2. **Create a Discord webhook for each channel.** Channel settings → Integrations → Webhooks → New Webhook, then copy the URL.
3. **Get an OpenAlex API key.** Create a free account at openalex.org and copy the key from openalex.org/settings/api. The free daily allowance is more than enough.
4. **Add two repository secrets** (Settings → Secrets and variables → Actions):
   - `OPENALEX_API_KEY` — the key from step 3
   - `DISCORD_WEBHOOKS` — a JSON object mapping each channel `id` in `config.yaml` to its webhook URL:

     ```json
     {
       "journals": "https://discord.com/api/webhooks/…",
       "indo-european": "https://discord.com/api/webhooks/…",
       "japonic-koreanic": "https://discord.com/api/webhooks/…"
     }
     ```

     Channels without a webhook are skipped.
5. **Run it once by hand.** Actions → Stammbaum → Run workflow. On the first run each channel gets a short notice and the five newest papers; everything older is marked as seen. After that it runs every morning at 07:17 JST and posts only new papers.

If you forked the repository, enable workflows on the Actions tab first; GitHub turns them off on forks.

## Configuration

Everything lives in `config.yaml`.

| Key | Meaning |
|---|---|
| `settings.lookback_days` | How far back to look each run (already-posted papers are skipped) |
| `settings.max_posts_per_run` | Maximum posts per channel per run |
| `channels[].id` | Name used in `DISCORD_WEBHOOKS` |
| `channels[].sources` | One or more of the sources below |
| `channels[].exclude` | Regular expressions; matching papers are dropped |

Source types:

- `openalex` with `search:` — searches titles and abstracts. Supports `AND`, `OR`, `NOT`, parentheses and `"quoted phrases"`; commas are not allowed. Add `fulltext: true` to search full text instead.
- `openalex` with `journals:` — a list of journal names. Their OpenAlex IDs are looked up on the first run and cached in `state/journals.json`; a warning is logged if no exact match is found.
- `jstage` with `keywords:` — each keyword is searched separately. `field:` selects `text` (default, full text), `article` (title), `abst` (abstract) or `keyword`.
- `arxiv` with `query:` — an arXiv API query such as `abs:"sound change"`.

To check results without posting:

```sh
pip install -r requirements.txt
OPENALEX_API_KEY=… python watch.py --dry-run --only japonic-koreanic
```

## Notes

- Posted papers are recorded in `state/seen.json`, which the workflow commits after each run. Deleting a channel's entry makes it start over as a first run.
- If one source fails, the others still run; the workflow is then marked as failed so GitHub notifies you by email.
- GitHub may pause scheduled workflows in repositories with no activity for a long time. If that happens, re-enable it on the Actions tab.

## License

MIT

---

## 日本語

歴史言語学の新着論文を、語族やトピックごとに Discord のチャンネルへ振り分けて投稿する bot です。Google Scholar Alert のようなものを、系統樹の枝ごとにチャンネルを分けて受け取れます。

GitHub Actions で1日1回動くので、サーバーの管理も費用も要りません。

取得元

- **OpenAlex**：世界中の雑誌論文。チャンネルごとの検索式か、雑誌名の一覧で探します
- **J-STAGE**：国内の雑誌論文。日本語のキーワードで探します
- **arXiv**：プレプリント。計量・系統の方法論の論文に向いています

最初から入っている `config.yaml` には、主要誌（Diachronica、Journal of Historical Linguistics など）、印欧語、日琉・朝鮮語、テュルク・モンゴル・ツングース・ニヴフ・アイヌ、漢語・シナ＝チベット、計量・系統の方法論のチャンネルがあります。自由に書き換えてください。コードには歴史言語学に固有の部分はないので、ほかの分野にも使えます。

### 準備（15分ほど）

1. **このリポジトリをもとに自分のリポジトリを作る**
   フォークするか、ファイルを新しいリポジトリにコピーします。非公開のリポジトリでも、Actions の無料枠に収まります。
2. **チャンネルごとに Discord の Webhook を作る**
   チャンネルの設定 → 連携サービス → ウェブフック → 新しいウェブフック、と進み、URL をコピーします。
3. **OpenAlex の API キーを取る**
   openalex.org で無料アカウントを作り、openalex.org/settings/api にあるキーをコピーします。1日の無料枠で十分足ります。
4. **Secret を2つ登録する**（Settings → Secrets and variables → Actions）
   - `OPENALEX_API_KEY`：手順3のキー
   - `DISCORD_WEBHOOKS`：`config.yaml` のチャンネル `id` と Webhook URL の対応を、上の英語版の例と同じ JSON で書きます。Webhook を登録していないチャンネルは飛ばされます。
5. **一度手動で動かす**
   Actions → Stammbaum → Run workflow を押します。1回目は各チャンネルに案内文と最新の5件だけが流れ、それより前の論文は既読として記録されます。以後は毎朝 7:17 に、新しく出た論文だけが流れます。

フォークした場合は、先に Actions タブでワークフローを有効にしてください。フォーク先では GitHub が初めは止めています。

### 設定

すべて `config.yaml` で設定します。

- `settings.lookback_days`：毎回どれだけ前の論文まで見るか（投稿済みのものは除きます）
- `settings.max_posts_per_run`：1回の実行で1チャンネルに流す上限
- `channels[].id`：`DISCORD_WEBHOOKS` で使う名前
- `channels[].exclude`：正規表現。題名や抄録が当たる論文は流しません

取得元の書き方

- `openalex` と `search:`：題名と抄録を検索します。`AND` `OR` `NOT`、かっこ、`"…"` による語句検索が使えます。カンマは使えません。`fulltext: true` を付けると全文検索になります
- `openalex` と `journals:`：雑誌名を並べます。初回に OpenAlex 上の ID を調べて `state/journals.json` に保存し、完全に一致する誌名がなかった場合はログに注意を出します
- `jstage` と `keywords:`：語を1つずつ検索します。`field:` で `text`（全文、標準）、`article`（題名）、`abst`（抄録）、`keyword` を選べます
- `arxiv` と `query:`：`abs:"sound change"` のような arXiv API の検索式を書きます

投稿せずに結果だけ確かめたいときは、`--dry-run` を付けて実行します（英語版のコマンド例を参照）。

### 補足

- 投稿済みの論文は `state/seen.json` に記録され、実行のたびにワークフローが自動でコミットします。あるチャンネルの記録を消すと、そのチャンネルは初回の扱いに戻ります
- 取得元の1つが落ちても、ほかの取得元はそのまま続けます。そのときは実行が失敗の表示になり、GitHub からメールが届きます
- 長いあいだ動きのないリポジトリでは、GitHub が定期実行を止めることがあります。止まっていたら Actions タブから有効に戻してください

### ライセンス

MIT
