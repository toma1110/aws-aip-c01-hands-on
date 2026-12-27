# 低品質RAGを測定して改善する

RAGの回答が期待どおりでないとき、検索と生成を分けて測ります。この演習では同じ4問を使い、filterなしと`document_type=runbook` filterありを比較します。実測では検索順位が改善しても、生成回答に根拠外の「重要」「原因を特定する上で重要」という表現が残りました。検索順位、生成回答、citation、token数、latencyを一続きで保存し、検索が良好でもprompt/生成側に低品質の原因が残ることを確かめます。

## 到達点

- `sample/documents.json`から4つの本文fileと4つのmetadata fileを作れる
- Amazon Bedrock Knowledge BasesとS3 Vectorsでfilterなし/ありを比較できる
- 検索結果をAmazon Nova Microへ渡し、回答とcitationを確認できる
- Recall@2、MRR、answer correctness、faithfulness、token数、latencyで採否を決められる
- 失敗箇所を切り分け、作成したAWS resourceを残さず削除できる

## 前提

- AWS Consoleへサインインできること
- Regionとして`us-east-1`を使用できること
- CloudShellでAWS CLI、Python 3、`jq`を実行できること
- Amazon Titan Text Embeddings V2と、us-east-1でのNova Micro米国内推論profile利用を確認できること
- S3、S3 Vectors、Bedrock Knowledge Bases、および実行時に作る専用IAM role/policyを作成・参照・削除できる権限があること

長期credentialやaccess keyは作成しません。合成データだけを使用し、実際の利用者情報や業務データはuploadしないでください。

## 料金の目安

AWS Price List APIで2026-08-12に確認した価格（安全修正前の実測時点）です。Price Listのeffective dateはすべて2026-08-01です。

- Titan Text Embeddings V2 on-demand input: USD 0.00002 / 1K tokens
- Nova Micro on-demand input: USD 0.000035 / 1K tokens
- Nova Micro on-demand output: USD 0.00014 / 1K tokens
- S3 Vectors Tier 1 / Tier 2: USD 0.055 / 1,000 requests
- S3 Vectors QueryVectors: USD 0.0000025 / request

通常のS3 request/storageも別途発生します。このsample 4文書、8検索、8生成の実行は通常USD 0.01未満ですが、再実行前に現在の価格を確認してください。

## 実行するfile

この公開directoryで実行に使うfileは次の3つです。

- [`sample/documents.json`](sample/documents.json): 4つの合成runbook/FAQ
- [`sample/queries.json`](sample/queries.json): 4問、正解document ID、回答に必要な語
- [`scripts/run_h1_cloudshell.sh`](scripts/run_h1_cloudshell.sh): 作成、ingestion、検索、生成、評価、cleanupを行うscript


## CloudShellで実行する

### 1. Regionと呼び出し元を確認する

AWS Console右上で`米国東部（バージニア北部）`を選び、CloudShellを開きます。terminalで次を実行します。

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

アカウントとロールが実習用で、両モデルと推論プロファイルの状態が `ACTIVE` であることを確認します。埋め込み用の Titan Text Embeddings V2 は直接呼び出します。回答生成用の Nova Micro は米国内の推論プロファイルを使うため、米国内の別リージョンで処理される場合があります。配布された合成データだけを使ってください。

### 2. 3つのファイルをCloudShellのホームに保存する

上のリンクから各ファイルを開き、GitHub の「Download raw file」で保存します。スクリプトの改行は LF のままにします。CloudShell の「アクション」→「ファイルのアップロード」で3つを個別にアップロードし、次のコマンドですべてホーム直下にあることを確認します。

```bash
ls -l ~/run_h1_cloudshell.sh ~/documents.json ~/queries.json
```

### 3. 一度の実行で変更前後を比べる

> **再実行の前に**　同じ実行IDは使いません。作業フォルダが既にあるとスクリプトは停止します。前の実行の結果が `unknown` だった場合や、途中で止まった場合は、先に「cleanupと残存確認」の手順で状態を確かめてください。

次のコマンドを1回実行します。実行IDは省略するとUTC時刻から自動で決まります。指定する場合は第3引数に小文字の英数字とハイフンで1～24文字の未使用のIDを渡します。

```bash
bash ~/run_h1_cloudshell.sh ~/documents.json ~/queries.json
```

開始時に表示される `H1_RUN_ID` を控えます。作業フォルダは `~/aip-c01-h1-<実行ID>` です。S3バケット名にはランダムな文字列が含まれるため、作業フォルダ内の `policy.json` のS3 ARNで正確な名前を確認します。途中で止まると結果ファイルが作られないことがあります。スクリプトの終了後に後片付けの結果を確認し、回答の忠実性は引用元と照合して別のメモに記録します。

## scriptが行うAPI処理

1. `documents.json`を4つの`<id>.txt`へ変換する
2. 各本文に対応する`<id>.txt.metadata.json`を作り、`document_id`と`document_type`を入れる
3. source S3 bucketへ本文4件とmetadata 4件をuploadする
4. 1024次元、float32、cosineのS3 vector bucket/indexを作る
5. Titan Text Embeddings V2、source S3、S3 Vectorsだけを許可するservice roleを作る
6. Knowledge BaseとS3 data sourceを作り、ingestionが`COMPLETE`になるまで待つ
7. 同じ4問をfilterなしで`Retrieve`し、上位2件、score、latencyを保存する
8. `document_type=runbook`の`equals` filterを付け、同じ4問を再度`Retrieve`する
9. 各検索結果の本文をNova Microの`Converse`へ渡し、回答末尾に`[document-id]`形式のcitationを出す
10. Converse responseの`usage.inputTokens`、`usage.outputTokens`、`usage.totalTokens`と実測latencyを保存する
11. sample固有のfaithfulness proxyを計算し、manual review欄を`MANUAL_REVIEW_REQUIRED`として保存する
12. metricを計算し、最後に依存順で全resourceを削除する

S3 Vectorsはsemantic searchを使用します。この演習はhybrid searchを扱いません。

## 保存される結果

CloudShellの`~/aip-c01-h1-<run-id>/results/`に次が保存されます。

- `retrieval-results.json`: phase/queryごとのretrieved document ID
- `retrieval.ndjson`: rank、score、retrieval latency
- `generation-details.json`: 回答、citation、retrieved本文、token usage、generation latency、proxy、manual faithfulnessとrationale
- `metrics.json`: Recall@2、MRR、retrieval latency
- `generation-metrics.json`: correctness、faithfulness proxy、manual review status、token合計、generation latency
- `ingestion.json`: ingestion件数
- `cleanup.json`: resourceの最終状態
- `final-evidence.json`: 上記をまとめた実行結果

CloudShellの`アクション`→`ファイルのダウンロード`から必要なfileを取得できます。CloudShell内の`final-evidence.json`は再検査用のraw結果で、run固有のresource prefixを含みます。またmanual faithfulnessは`null`、rationaleは`MANUAL_REVIEW_REQUIRED`です。raw結果は変更せず、下記のmanual review結果を別のメモへ記録してください。結果を共有する場合は、account ID、resource名、絶対path、credentialを含めず、回答・citation・token・latency・cleanup結果も書き換えないでください。

## metricと採否

- Recall@2: 正解documentが上位2件に含まれる割合
- MRR: 正解documentが1位なら1、2位なら0.5として平均した値
- answer correctness: `queries.json`の`required_terms`が回答にすべて含まれる割合
- faithfulness proxy: citationがretrieved context内にある、`required_terms`がcited本文にある、`unsupported_claims`に登録した既知表現が回答だけに現れない、というsample固有の自動検査
- faithfulness: 回答中のすべての実質的な主張がcited document本文で支持されるかを人が読み、true/falseと短いrationaleを記録した割合
- token数: Converse APIが返す`usage`を合計した実値
- latency: CLI呼び出しの直前からresponse保存直後までの経過時間

filterを採用する条件は次の両方です。

1. improved Recall@2がbaseline Recall@2以上
2. improved MRRがbaseline MRRより厳密に大きい

2026-08-12の安全修正前の実測では、Recall@2は1.00→1.00、MRRは0.75→1.00、平均retrieval latencyは1,205.00ms→1,174.75msとなり、filterを採用しました。latencyは環境や時刻で変わるため、採否条件ではなく副作用として併記します。

生成側はbaseline/filter後ともanswer correctness 1.00、manual faithfulness 0.75、sample固有proxy 0.75でした。平均generation latencyは1,438.50ms→1,314.75ms、total tokensは882→915です。q4は必要な`DNS`、`target health`、`timeout`を含むためcorrectnessは合格しましたが、baselineの「重要なステップ」とfilter後の「原因を特定する上で重要」はcited runbookにありません。そのためmanual reviewで両方のfaithfulnessを失敗としました。

この結果から、検索metricが悪い場合はfilter、metadata、chunking、embeddingを先に調べます。今回のq4のように検索metricが良くcitation先も正しいのに根拠外表現がある場合は、Knowledge Baseを作り直す前にprompt、渡したcontext、generation model、出力制約を調べます。検索改善だけで回答改善を断定しません。

## faithfulness proxyとmanual review

`sample/queries.json`の`unsupported_claims`には、今回すでに確認した根拠外表現だけを登録します。たとえばq4には`重要`と`原因を特定`があります。別の表現で同じ主張が生成された場合や、未登録の因果・推奨・程度表現はproxyを通過する可能性があります。したがってproxyを「全実質主張が支持された」という判定には使いません。

再実行後は各generation rowについて次を行います。

1. 回答を一文または一つの実質主張ずつに分ける
2. 各主張を`citation_ids`が指す`retrieved.text`と照合する
3. 全主張が明示的に支持されれば`faithfulness: true`、一つでも根拠外なら`false`にする
4. 根拠外または支持された範囲を`faithfulness_rationale`へ一文で記録する
5. `baseline`と`improved`を分け、`faithfulness: true`の件数をそれぞれ4で割ってfaithfulnessを計算する
6. `phase`、`query_id`、faithfulness、rationaleを別のメモへ記録し、raw結果と対応付ける
7. 新しく繰り返し検出したい表現があれば、次回実行前に`sample/queries.json`の`unsupported_claims`へ追加し、proxyを補助検査として使う

未知の根拠外主張はproxyがtrueでもmanual faithfulnessをfalseにできます。proxyとmanual値の相違はエラーではなく、proxyの限界を示す記録です。

## 失敗したときの確認順

### ingestionが失敗する

```bash
aws bedrock-agent get-ingestion-job \
  --knowledge-base-id <KB_ID> \
  --data-source-id <DS_ID> \
  --ingestion-job-id <JOB_ID> \
  --region us-east-1 --no-cli-pager
```

service roleのTitan InvokeModel、source bucket read、S3 Vectors操作権限、1024次元、metadata JSON、data source prefixを確認します。

### filter結果が0件になる

`<id>.txt.metadata.json`が本文と同じS3 prefixにあり、`document_type`の値が`runbook`であることを確認します。ingestionをやり直す前にmetadataのkey/valueとJSON構造を確認してください。

### 生成が失敗する

Nova Microと`us.amazon.nova-micro-v1:0`の米国内推論profileが利用可能か、Converse利用権限があるか、retrieval responseに本文が含まれるかを確認します。検索結果が正常ならKnowledge Baseを作り直さず、generation callだけを切り分けます。

## cleanupと残存確認

scriptは作成したdata source、Knowledge Base、vector index/bucket、今回投入したsource object、source bucket、inline policy、service roleを順に削除します。S3 objectは今回の実行で投入対象として登録したkeyだけが削除対象です。

終了時に`H1_RUN_EXIT_CODE`と`cleanup.residual_count`を確認します。作業フォルダ内の`results/cleanup.json`と`results/final-evidence.json`にも状態が記録されます。exit codeが0で、residual_countが0、各確認が`absent`であることを確認してください。`unknown`、権限エラー、通信失敗は残存なしを意味しません。確認できない場合は追加削除や再実行をせず、権限・接続を直して状態を再確認します。

残存がある場合は、スクリプトが出力した実行IDと、作業フォルダの`policy.json`に記録されたS3 ARNを照合し、今回自分が作成したリソースだと確認できるものだけを扱います。Knowledge BaseやS3 Vectorsはコンソールで名前・ID、S3はARN中のbucket名、IAMロールは`results/role-create.json`等の作成記録と実行IDの対応を確認します。所有や今回の作成が確認できないリソースは削除せず、管理者へ相談してください。残存が解消し、各対象が不在と確認できてから新しい実行IDで再実行します。共通ログなど演習で作成していないresourceは削除しません。
## 公式情報

- https://docs.aws.amazon.com/AmazonS3/latest/userguide/s3-vectors-bedrock-kb.html
- https://docs.aws.amazon.com/bedrock/latest/userguide/kb-permissions.html
- https://docs.aws.amazon.com/bedrock/latest/userguide/kb-test-config.html
- https://docs.aws.amazon.com/bedrock/latest/userguide/model-parameters-titan-embed-text.html
- https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference-call.html
