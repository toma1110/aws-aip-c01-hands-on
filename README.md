# AWS Certified Generative AI Developer - Professional 試験対策（AIP-C01）

Udemy講座の実習手順と復習用のメモをまとめています。[MIT License](LICENSE)で公開しています。

**復習だけなら**、下の[章一覧](#講座の全10章)から読みたい資料を開いてください。AWSへのサインインや教材のダウンロードは不要です。

## 4つの実習

第2章と第4章ではAWSを使い、利用料が発生する場合があります。第3章と第6章は手元のPCだけで実行できます。実習ごとに、下のリンクから準備を始めてください。

| 講義と手順書 | 用意する環境 | 結果から考えること |
| --- | --- | --- |
| 第2章・[第10講 H1 検索と回答の比較](sections/s02/h1/README.md) | AWS CloudShell | 同じ4問で手順書に絞る前後を比較。検索順位が上がっても、回答のすべてに根拠があるか。 |
| 第3章・[第20講 H2 書き込み前の承認](sections/s03/h2/README.md) | PCでPython 3.10以上 | 承認、拒否、時間切れで、処理は再開したか。チケットは更新されたか。 |
| 第4章・[第28講 H3 情報保護と権限](https://github.com/toma1110/aws-aip-c01-hands-on/tree/11bcec9a4558045e43ace7f9ed2339ca718d0259/sections/s04/h3) | PCでPython 3.10以上とAWS CloudShell | PCで出力・ログ・ツール引数・検索文書を比較。AWSでは何を保護できるか、どのGuardrailに対する操作を許可する設定か。 |
| 第6章・[第42講 H4 更新の判断](https://github.com/toma1110/aws-aip-c01-hands-on/blob/7d8ee0e21840ede4f4e3fe9bf12892c430b85552/sections/s06/h4/README.md) | PCでPython 3.11以上 | 固定データで品質、遅延、費用を比較。平均が改善しても更新を止めるのはどんな場合か。 |

### 教材の取り方

- 第10講はCloudShellのホームに同名のファイルがないか先に確認します。手順書の3ファイルを個別に保存し、実行前に3点とも `OK` になることを確かめます。第20講は最新版のZIPを新しい場所に展開します。
- 第28講と第42講は講義の資料で指定された版を使います。上の表のリンクを開き、URLの `tree/`（第28講）または `blob/`（第42講）の直後にある40桁の英数字を、手順書に沿って使います。
- 最新の資料をまとめて手元で読みたい場合は、次の方法でも取得できます。第28講と第42講を実行する場合は、指定された版を別に取得してください。

```bash
git clone https://github.com/toma1110/aws-aip-c01-hands-on.git
cd aws-aip-c01-hands-on
```

**AWSを使う前に**　実習用のアカウント、バージニア北部（`us-east-1`）の利用可否、必要な権限、最新の料金と利用上限を手順書で確認します。

- 第10講は米国内の別リージョンで回答を生成する場合があります。処理場所に制約がある方は、[Nova Microの仕様](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-micro.html)で `us.amazon.nova-micro-v1:0` の表を開き、`us-east-1` からの送信先（Destination Regions）がすべて利用可能か、実行前に確認してください。
- 第28講では、PC上の模擬結果とAWSでの検証結果を分けて確認します。

## 実習が終わったら

実習直後に各手順書に沿って片付け、[第10章の確認表](sections/s10/README.md)に結果を控えます。場所や対象を特定できないときは削除や再実行を止めてください。

- **第10講**　同じ実行の終了コードと `cleanup.json` の `residual_count` がともに0で、4項目すべてが `absent` かを確認します。`unknown` は未確認です。
- **第20講**　実習時と片付け時の保存先が一致し、`removed` に `tickets.json` と `audit.json` の両方があり、`remaining` が `[]` かを確認します。
- **第28講**　CloudShellの `cleanup.json` とGuardrailsの一覧で、今回のGuardrailが残っていないことを確認してから、PCの今回の保存先だけを片付けます。`state_dir` がメモと一致し、`removed` に `baseline.json` と `improved.json` がそろい、`remaining` が `[]` で終了コードが0かを確認します。
- **第42講**　今回の出力先だけを片付けて `remaining` が `[]` かを確認します。変更したファイルや追加したファイルが残ったら、削除を進めずに内容を確認します。

## 講座の全10章

| 章 | テーマ |
| --- | --- |
| 第1章 | はじめに・[第2講と第3講の演習メモ（任意）](sections/s01/README.md) |
| 第2章 | 基盤モデル・プロンプト・RAG・[第5〜11講の演習・実習](sections/s02/README.md) |
| 第3章 | エージェント・Strands・MCP・[第15〜19講・第21講の演習と第20講の記入例](sections/s03/README.md) |
| 第4章 | AI安全性・セキュリティ・ガバナンス・[マスキング後の判断・日本語PDFと英語メールの保護・APIの記録・モデル更新の評価](sections/s04/README.md) |
| 第5章 | コスト・性能・可観測性・[費用・待ち時間・運用改善を考える6問](sections/s05/README.md) |
| 第6章 | 評価・テスト・トラブルシューティング・[H4の手順・第43講の4分演習・評価と原因調査の復習6問](sections/s06/README.md) |
| 第7章 | [試験で迷いやすい比較30選と復習先](sections/s07/README.md) |
| 第8章 | Domain別の知識定着問題100問・[迷った一問の復習メモ](sections/s08/README.md) |
| 第9章 | [模擬試験2回の時間配分と復習メモ](sections/s09/README.md) |
| 第10章 | [第57講　実習の片付け記録を見直す](sections/s10/README.md)・[第58講　次の復習を一つ決める（2分）](sections/s10/README.md#第58講次の復習を一つ決める) |

各実習の後片付けは実習直後に済ませてください。第10章では、記録を見直し、AWSリソースなどが残っていないか再確認します。

## 安全上の共通ルール

- 実際の認証情報、個人情報、本番データをサンプルやログへ入れないでください。
- AWSリソースを作成する前に、対象リージョン、最新料金、サービス利用上限、必要権限を各実習READMEで確認してください。
- 後片付けで`unknown`やエラーが出た場合は完了とみなさず、対象を確認してください。所有者や用途が不明な資源を削除しないでください。
