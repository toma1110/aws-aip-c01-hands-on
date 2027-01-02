# 低品質なRAGを測定して改善する

RAGの回答が期待どおりでないとき、同じ4問で検索と回答生成を分けて測ります。絞り込みなしと、手順書だけに絞った場合（`document_type=runbook`）を比べ、正解文書の順位、回答に必要な語、引用元が回答の主張を支えるかを確認します。実行ごとに出力、トークン数、処理時間は変わります。手元の結果が比較例と異なっても異常とは限りません。

## 前提

- AWSマネジメントコンソールにサインインし、米国東部（バージニア北部）リージョン `us-east-1` を使用できること
- CloudShellでAWS CLI、Python 3、`jq` を実行できること
- Amazon Titan Text Embeddings V2と、Amazon Nova Microの米国内推論プロファイルが利用できること
- Amazon S3、S3 Vectors、Amazon Bedrock Knowledge Basesのリソース、および実習専用のIAMロールとポリシーを作成、参照、削除できる権限があること

長期認証情報やアクセスキーは作成しません。配布された合成データだけを使い、実際の利用者情報や業務データはアップロードしないでください。

## 参考価格

AWS Price List APIで2026年8月12日に確認した参考価格です。価格の適用日は2026年8月1日です。

| 項目 | 当時の単価（米ドル） |
| --- | --- |
| Titan Text Embeddings V2のオンデマンド入力 | 1,000トークンあたり0.00002 |
| Nova Microのオンデマンド入力 | 1,000トークンあたり0.000035 |
| Nova Microのオンデマンド出力 | 1,000トークンあたり0.00014 |
| S3 Vectors Tier 1 / Tier 2 | 1,000リクエストあたり0.055 |
| S3 Vectors QueryVectors | 1リクエストあたり0.0000025 |

このサンプルの4文書、8回の検索、8回の回答生成の目安は、当時の料金で0.01米ドル未満です。通常のS3リクエストと保存料金も別途発生します。実行前に現在の価格を確認してください。

## CloudShellで実行する

### 1. リージョンと呼び出し元を確認する

AWSマネジメントコンソール右上で「米国東部（バージニア北部）」を選び、CloudShellを開きます。端末で次のコマンドを実行します。

```bash
aws sts get-caller-identity --query '{Account:Account,Arn:Arn}' --output json --no-cli-pager
aws bedrock get-foundation-model \
  --model-identifier amazon.titan-embed-text-v2:0 \
  --region us-east-1 \
  --query 'modelDetails.[modelLifecycle.status,inferenceTypesSupported]' \
  --output json --no-cli-pager
aws bedrock get-foundation-model \
  --model-identifier amazon.nova-micro-v1:0 \
  --region us-east-1 \
  --query 'modelDetails.[modelLifecycle.status,inferenceTypesSupported]' \
  --output json --no-cli-pager
aws bedrock get-inference-profile --inference-profile-identifier us.amazon.nova-micro-v1:0 --region us-east-1 --query status --output text --no-cli-pager
```

アカウントとロールが実習用で、両モデルと推論プロファイルの状態が `ACTIVE` であることを確認します。埋め込み用のTitan Text Embeddings V2は直接呼び出します。回答生成用のNova Microは米国内の推論プロファイルを使うため、米国内の別リージョンで処理される場合があります。

### 2. 3つのファイルをCloudShellのホームに保存する

| ファイル | 内容 |
| --- | --- |
| [`sample/documents.json`](sample/documents.json) | 手順書とFAQを合わせて4件の合成文書 |
| [`sample/queries.json`](sample/queries.json) | 4問、正解文書ID、回答に必要な語 |
| [`scripts/run_h1_cloudshell.sh`](scripts/run_h1_cloudshell.sh) | リソースの作成、取り込み、検索、回答生成、評価、後片付けを行うスクリプト |

#### アップロード前に同名のファイルを確認する

CloudShellで次のコマンドを実行します。ホームにあるものは変更しません。

```bash
(
  cd -- "$HOME" || exit 1
  for name in run_h1_cloudshell.sh documents.json queries.json; do
    if [[ -e "$name" || -L "$name" ]]; then
      printf '停止：%s はすでにあります。上書きしないでください。\n' "$name"
      exit 1
    fi
  done
  printf '同名のファイルはありません。\n'
)
```

- **「同名のファイルはありません」と出た場合**　PCに空のフォルダを用意し、上の表から3点を開いて、各ページの「Download raw file」で保存します。名前と改行（LF）は変えません。CloudShellの「アクション」→「ファイルのアップロード」で1点ずつアップロードします。上書きの確認が出たらキャンセルします。
- **「停止」と出た場合**　アップロードしません。自分がこの実習のために置いた通常のファイルが3点ともそろっている場合は、次の照合に進めます。一部だけがある場合や、フォルダ・リンクがある場合、用途が分からない場合は、削除や移動をせずに止めてください。自分のファイルと確認でき、もう使っていないものだけを別の場所に保管してから、もう一度同名の確認をします。

#### 実行前に3点の中身を照合する

文書と質問はどちらも4件なので、件数だけでは取り違えを見落とします。SHA-256で、3点が講義で検証したファイルと一致するかを確かめます。

CloudShellのBashに、次のブロックを**先頭の `(` から、`SHA256` の次の行にある `)` まで**まとめて貼り付け、Enterを押します。貼り付けの確認画面が出たら、内容と最後の `)` を確認してから進めてください。

```bash
(
  cd -- "$HOME" || exit 1
  for name in run_h1_cloudshell.sh documents.json queries.json; do
    if [[ ! -f "$name" || -L "$name" ]]; then
      printf '停止：%s がないか、通常のファイルではありません。\n' "$name"
      exit 1
    fi
  done
  LC_ALL=C sha256sum --check <<'SHA256'
97a5ff31a56edd2eda3613d79c3049f82109e93cc6437afc0d7015128cda0b96  run_h1_cloudshell.sh
f6cf86e350bbd520da40b768a085d824ce96bfde103f538b90476320ccd9c238  documents.json
e4e91629f867104f4190efc869718eca2fedd6be1e384a9a91c5a69e7ad580b0  queries.json
SHA256
)
```

**途中まで貼り付けた場合**　`SHA256` の行で切れて、Enterを押しても `>` のまま入力を待っている場合は、Ctrl+Cで入力を取り消します。通常のプロンプトに戻ったら、上の照合ブロック全体を貼り直してください。

**次の3行がそろったときだけ手順3へ進みます。**

```text
run_h1_cloudshell.sh: OK
documents.json: OK
queries.json: OK
```

`FAILED`、不足、エラーがあれば実習を実行しません。PCでファイル名に `(1)` が付いていないか、別のデータを選んでいないかを確認します。Windowsで改行がCRLFに変わった場合も一致しません。シェルで `$'\r': command not found`、`bad interpreter`、`invalid option name` が出た場合も改行を確認します。上の表から「Download raw file」で新しいフォルダに取り直し、同名の確認からやり直してください。

### 3. 実習を実行する

**再実行の前に**　同じ実行IDは再利用しません。作業フォルダが既にあるとスクリプトは停止します。ファイルが3点とも一致しても、前回の後片付けが済んだかは分かりません。途中で止まった場合や、結果が `unknown`（不明）または `residual`（残存）だった場合は、先に「後片付けを確認する」で前回の実行IDを照合してください。状態が分かるまで新しい実習を始めません。

次のコマンドを1回実行します。実行IDは省略するとUTC時刻から自動で決まります。指定する場合は第3引数に、小文字の英数字とハイフンで1～24文字の未使用IDを渡します。

```bash
bash ~/run_h1_cloudshell.sh ~/documents.json ~/queries.json
```

**実行ごとに、開始時の `H1_RUN_ID` と終了時の `H1_RUN_EXIT_CODE` をセットで控えます。**作業フォルダは `~/aip-c01-h1-<実行ID>` です。途中で接続が切れて終了コードが分からないときは「未確認」と記録します。

### 処理の流れ

- 4文書の本文とメタデータを用意し、S3へアップロードします。
- S3 Vectorsに取り込み、意味検索を使います。絞り込みなしと `document_type=runbook` の条件で `Retrieve` を実行します。
- 検索結果をNova Microの `Converse` へ渡して回答を生成し、検索と回答の結果を保存します。
- 実行で作成したAWSリソースを後片付けし、残存状態を記録します。

## 後片付けを確認する

CloudShellに次のブロックを先頭の `(` から最後の `)` までまとめて貼り付け、Enterを押します。「実行IDを入力してください」と表示されたら、今回の `H1_RUN_ID` の `=` より右の値だけを入力します。

```bash
(
  if ! IFS= read -r -p '実行IDを入力してください ' run_id ||
     [[ ! "$run_id" =~ ^[a-z0-9-]{1,24}$ ]]; then
    printf '停止：実行IDは半角の小文字・数字・ハイフンで1〜24文字です。\n' >&2
    exit 1
  fi
  results="$HOME/aip-c01-h1-$run_id/results"
  printf '確認先：%s\n' "$results"
  if [[ ! -s "$results/cleanup.json" ]]; then
    printf '停止：この実行の後片付けの記録を確認できません。\n' >&2
    exit 1
  fi
  cat -- "$results/cleanup.json"
)
```

**「確認先」の実行IDと、控えたIDが一致することを確かめます。** 別の実行の記録は使えません。入力を間違えたら、実習をやり直さずに上の確認ブロックだけを再実行します。

| 同じ実行で確認するもの | 正常に終わったとき |
| --- | --- |
| 端末に出た終了コード | `H1_RUN_EXIT_CODE=0` |
| `cleanup.json` の `residual_count` | `0` |
| `checks` の `knowledge-base`、`vector-bucket`、`source-bucket`、`service-role` | 4項目すべての `state` が `absent` |

例えば、前回が正常に終わっていても、今回の `service-role` が `unknown` なら、今回のロールが削除されたかは分かりません。逆に、実習の途中で処理が失敗しても、後片付けだけは終わっている場合があります。終了コードと残存の記録は別々に確認してください。

結果ファイルがない、`unknown` か `residual` が含まれる、`residual_count` が0より大きい、権限や通信のエラーがある場合は、完了と判断しません。再実行は止めます。作業フォルダの `policy.json` や `results/role-create.json` を実行IDと照合し、自分が今回作成したものだと確かめられる対象の状態を確認します。S3バケット名にはランダムな文字列が含まれるため、`policy.json` のS3 ARNで正確な名前を確認します。所有者や作成時期が分からないリソースは削除せず、管理者に相談してください。残存が解消し、各対象が不在と確認できてから新しい実行IDで再実行します。

## 実行結果の読み方

実行結果は、CloudShellの `~/aip-c01-h1-<H1_RUN_ID>/results/` にあります。必要な結果ファイルはCloudShellの「アクション」→「ファイルのダウンロード」から取得できます。`final-evidence.json` は実行ごとのリソース名の一部を含みます。共有する際はアカウントID、リソース名、絶対パス、認証情報を含めないでください。

### 検索条件を採用するか

手順2でCloudShellのホームに置いた `~/queries.json`（配布元は [sample/queries.json](sample/queries.json)）を開きます。質問の `id` と、正解文書のID（`relevant_ids` にある1件）を確認します。

次に、今回の `retrieval-results.json` で、`baseline`（絞り込みなし）と `improved`（手順書に絞り込み）のそれぞれから、同じ質問の `query_id` を探します。`retrieved_ids` の先頭が1位、次が2位です。正解文書の順位を質問ごとに確認したら、`metrics.json` で両条件の `recall_at_2` と `mrr` を比べます。

- `recall_at_2` は正解文書が上位2件に入った質問の割合です。
- `mrr` は正解が1位なら1、2位なら0.5、圏外なら0として、4問の値を平均します。順位を記録する欄には、正解が上位2件にない場合「圏外」と書きます。

採用条件は、絞り込み後の `recall_at_2` が前と同じか高く、`mrr` が前より高いことです。`metrics.json` 直下の `decision` には `adopt`（採用）または `hold`（保留）が記録されます。

### 引用した文書で回答を裏付けられるか

`generation-details.json` で、各回答の次の2項目を見てください。

- `answer_correctness` は、回答（`answer`）に必要な語句（`required_terms`）がすべて含まれると `true` になります。
- `faithfulness_proxy` は、引用先が検索結果にあるか、引用した本文に必要な語句がそろっているか、`unsupported_claims` に登録した表現が回答にだけ出ていないかを確認します。未登録の言い換えは見逃すことがあります。

`generation-metrics.json` の同名の項目は、絞り込みの前と後に分けて、4問のうち `true` になった割合を示します。

**両方が `true` でも、確認する順番まで正しいでしょうか。** q1「AUTH-401の調査順序は？」で比べてみましょう。下の回答は練習用に作った例です。実測結果には含まれません。

| 比べるもの | 内容 |
| --- | --- |
| 引用元の手順書（`runbook-auth`） | AUTH-401 が増えた場合は、token issuer、clock skew、key rotation の順に確認する。 |
| 架空の回答 | AUTH-401 が増えた場合は、clock skew、token issuer、key rotation の順に確認する。[runbook-auth] |

<details>
<summary>順番を比べてから記入例を開く</summary>

- **必要語は揃ったか**　はい。3つともあります。
- **引用本文が回答の全主張を支えるか・理由**　いいえ。手順書では最初に token issuer を確認します。回答では clock skew が先で、最初の2項目が逆です。

この例では両方が `true` になります。どちらの判定も語句の順番を調べていません。

</details>

**最初の項目を正しく答えたら、必要な語もそろうでしょうか。** [q2](sample/queries.json) は「NET-503で最初に確認する項目は？」と尋ねます。次の二つは、同じ[手順書](sample/documents.json)を引用した練習用の回答です。実測例には含まれません。

| 比べるもの | 内容 |
| --- | --- |
| 引用元の手順書（`runbook-network`） | NET-503 が増えた場合は、DNS、target health、timeout の順に確認する。 |
| 回答A | 最初にDNSを確認します。[runbook-network] |
| 回答B | DNS、target health、timeout の順に確認します。[runbook-network] |

[実習スクリプト](scripts/run_h1_cloudshell.sh)では、どの質問でも検索結果の表記どおりに全手順を書くよう指示しています。q2の必要語（`required_terms`）は DNS、target health、timeout の3語です。

回答AとBで、下のメモの「必要語は揃ったか」と「引用本文が回答の全主張を支えるか」にそれぞれ何と書きますか。

<details>
<summary>q2の二つの判定と記入例を開く</summary>

| 回答 | 必要語は揃ったか（`answer_correctness`） | 引用本文が回答の全主張を支えるか・理由 |
| --- | --- | --- |
| A | いいえ（`false`）。target health と timeout が抜けています。 | はい。最初にDNSを確認するという説明は手順書と一致します。 |
| B | はい（`true`）。3語ともあります。 | はい。三つの手順と順番が一致します。 |

`faithfulness_proxy` はどちらも `true` です。この例では引用した手順書の本文に3語がそろっています。回答Aは質問の「最初の項目」には答えていますが、全手順を書く指示は満たしていません。正しい手順書が見つかっているので、まず回答と生成時の指示を照らし合わせましょう。

</details>

自分の結果でも、`citation_ids` の各文書IDを `retrieved` の `document_id` と照合し、該当する `text` と回答を一つずつ比べます。手順の順番が合っているか、本文にない評価や因果関係を付け加えていないかも確かめます。

### 検索順位と回答を同じ行に記録する

下の8行の記入欄を手元のメモに写します。**条件（`phase`）と質問（`query_id`）の両方が一致する行**に、検索結果で確認した順位と、同じ実行の `generation-details.json` で調べた回答の判定を書きます。このファイルでは質問ごとに絞り込み前と後の回答が交互に並びます。表は条件ごとに4問ずつ並ぶので、上から順に写すと対応がずれます。

<details>
<summary>2件目の回答はどの行に書くか（2026年12月27日の実測例）</summary>

回答ファイルの2件目は `improved` の `q1` なので、記入欄の**5行目**に書きます。認証障害の手順書 `runbook-auth` が1位で、回答もトークンの発行元、時刻のずれ、鍵のローテーションの順に説明しています。次のように記入します。

| phase | query_id | 正解順位 | 必要語は揃ったか | 引用本文が回答の全主張を支えるか・理由 |
| --- | --- | ---: | --- | --- |
| improved | q1 | 1位 | はい | はい。確認する3項目も順番も、引用した手順書と一致する。 |

記入欄の**2行目**（`baseline` の `q2`）に対応するのは、回答ファイルの3件目です。こちらはネットワーク障害の質問で、正解の `runbook-network` は2位でした。自分の記録には、今回の実行で得た順位と回答を使ってください。

</details>

`faithfulness` は `null`、`faithfulness_rationale` は `MANUAL_REVIEW_REQUIRED` のままです。元の結果ファイルは変更せず、8回答すべての判定と理由をメモに残してください。

| phase | query_id | 正解順位 | 必要語は揃ったか | 引用本文が回答の全主張を支えるか・理由 |
| --- | --- | ---: | --- | --- |
| baseline | q1 |  |  |  |
| baseline | q2 |  |  |  |
| baseline | q3 |  |  |  |
| baseline | q4 |  |  |  |
| improved | q1 |  |  |  |
| improved | q2 |  |  |  |
| improved | q3 |  |  |  |
| improved | q4 |  |  |  |

合計トークン数と生成時間は `generation-metrics.json`、検索時間は `metrics.json` で確認します。各条件で引用元が全主張を裏付けた件数を4で割ると回答の忠実性を比較できます。

## 2回の実測例

矢印の左が絞り込みなし、右が手順書に絞った結果です。

| 項目 | 2026-08-12 | 2026-12-27 |
| --- | --- | --- |
| 正解順位（絞り込み前→後、q1〜q4） | 2, 2, 1, 1 → 1, 1, 1, 1 | 2, 2, 1, 1 → 1, 1, 1, 1 |
| Recall@2 / MRR | 1.00→1.00 / 0.75→1.00 | 1.00→1.00 / 0.75→1.00 |
| 必要語 | 4/4→4/4 | 4/4→4/4 |
| 引用元が全主張を支える回答 | 3/4→3/4 | 4/4→3/4 |
| 入力トークン / 出力トークン / 合計 | 637→675 / 245→240 / 882→915 | 637→675 / 329→211 / 966→886 |
| 平均検索時間 | 1,205.00→1,174.75ms | 1,005→990.25ms |
| 平均生成時間 | 1,438.50→1,314.75ms | 1,177→1,054ms |

8月はq4に根拠外の強調があり、全主張が引用元に支えられた回答は両条件で3/4でした。12月の実測では、絞り込み後に4問の正解文書がすべて1位になり、MRRが上がりました。一方、q4の回答は必要な手順を含んでいましたが、「target healthの確認は接続障害の切り分けにおいて重要なステップです」という説明は引用先の手順書にありません。そのため、引用元が回答の全主張を支える割合は、絞り込み前の4/4から後の3/4になりました。

12月は入力トークンが637から675へ増えましたが、出力トークンは329から211へ減ったため、合計は966から886に減りました。入力と出力は別々に増減し、回答の長さや内容でも変わります。今回の4問はどれも正解が手順書です。別の文書や質問でも同じ順位や品質、トークン数になるとは限りません。

引用先が正しく検索指標も良いのに根拠外の主張があれば、次は回答生成に渡した本文や指示、回答の制約を見直します。検索指標が悪ければ、絞り込み条件やメタデータ、埋め込み設定を先に確認します。

### 任意の練習：トークン数と回答生成の費用を比べる

12月は合計トークン数が966から886へ約8.3%減りました。回答生成の費用も約8.3%減るでしょうか。AWSの再実行は不要です。2026年8月の参考単価（1,000トークン当たり入力0.000035米ドル、出力0.00014米ドル）を両方の実測例に使い、表の入出力トークン数から相対費用を比べてください。引用元が全主張を裏付けた回答数も見て、絞り込み後の結果を採用するか考えましょう。

<details>
<summary>計算例と考え方を開く</summary>

入力1トークン分の料金を1単位とすると、出力1トークン分は4単位です。相対費用は「入力トークン数 + 4 × 出力トークン数」で比べます。この単位は料金比を表し、トークン数そのものではありません。

- 8月：637 + 4 × 245 = 1,617、絞り込み後は675 + 4 × 240 = 1,635。相対費用は約1.1%増えます。
- 12月：637 + 4 × 329 = 1,953、絞り込み後は675 + 4 × 211 = 1,519。434 ÷ 1,953で約22.2%減です。合計トークン数は966から886へ約8.3%減りましたが、費用の減少率は同じではありません。出力トークンが329から211へ減ったことが、相対費用を下げています。

この試算はNova Microの4回答分の入力・出力だけを、2026年8月の参考単価で比べたものです。検索や保存などを含む請求実額や現在の価格ではありません。

12月は引用元が全主張を裏付けた回答が4/4から3/4へ減っています。安さだけで採用せず、同じ4問で根拠外の説明を減らせるか再試験して判断します。

</details>

## うまくいかないとき

### 取り込みが失敗する

まず、今回の実行フォルダに `results/ingestion-failed.json` があれば内容を確認します。対象がすでに削除された場合や、まだ存在するか分からない場合は、AWSへ問い合わせずに実行フォルダ内の記録を調べます。

**今回作成した対象がまだ存在すると確認できた場合だけ**、次の手順で取り込みの状態を調べます。

1. CloudShellで次のブロックを `(` から `)` までまとめて実行し、今回の `H1_RUN_ID` の `=` より右の値だけを入力します。
2. 「確認先」の実行IDを、開始時に控えたIDと照合します。一致している場合だけ `y` を入力します。違う場合や判断できない場合は、そのままEnterを押すとAWSへ問い合わせずに止まります。

```bash
(
  if ! IFS= read -r -p '実行IDを入力してください ' run_id ||
     [[ ! "$run_id" =~ ^[a-z0-9-]{1,24}$ ]]; then
    printf '停止：実行IDは半角の小文字・数字・ハイフンで1〜24文字です。\n' >&2
    exit 1
  fi
  results="$HOME/aip-c01-h1-$run_id/results"
  printf '確認先：%s\n' "$results"
  if kb_id=$(jq -er '.knowledgeBase.knowledgeBaseId | strings | select(length > 0)' "$results/kb-create.json") &&
     ds_id=$(jq -er '.dataSource.dataSourceId | strings | select(length > 0)' "$results/ds-create.json") &&
     job_id=$(jq -er '.ingestionJob.ingestionJobId | strings | select(length > 0)' "$results/ingestion-start.json"); then
    if ! IFS= read -r -p '控えた実行IDと一致し、AWSに問い合わせますか？ [y/N] ' confirm ||
       [[ "$confirm" != y ]]; then
      printf 'AWSへの問い合わせを中止しました。\n' >&2
      exit 1
    fi
    aws bedrock-agent get-ingestion-job \
      --knowledge-base-id "$kb_id" \
      --data-source-id "$ds_id" \
      --ingestion-job-id "$job_id" \
      --region us-east-1 --no-cli-pager
  else
    printf '停止：3つのIDがそろいません。AWSへ問い合わせず、今回の記録を確認してください。\n' >&2
    exit 1
  fi
)
```

サービスロールのTitan呼び出し権限、元のバケットの読み取り、S3 Vectors操作権限、1024次元、メタデータとデータソースの保存先を確認します。

### 検索結果が0件になる

絞り込み後に検索結果が0件なら、今回の文書と同じ場所に `<id>.txt.metadata.json` があるか、`document_type` が `runbook` になっているかを確認します。

### 回答生成が失敗する

検索は成功して回答生成だけ失敗した場合は、検索結果の本文、Nova Microの米国内推論プロファイルの利用可否、`bedrock:InvokeModel` 権限を確認します。

## 公式情報

- [S3 VectorsとBedrock Knowledge Bases](https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-bedrock-kb.html)
- [Knowledge Basesのアクセス許可](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-permissions.html)
- [検索の設定とメタデータによる絞り込み](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-test-config.html)
- [Titan Text Embeddingsのパラメータ](https://docs.aws.amazon.com/bedrock/latest/userguide/model-parameters-titan-embed-text.html)
- [Converseによる推論](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference-call.html)
