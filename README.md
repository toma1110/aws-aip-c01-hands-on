# AWS Certified Generative AI Developer - Professional (AIP-C01) 実習

Udemy講座「AWS Certified Generative AI Developer - Professional（AIP-C01）設計判断集中講座」の受講者向けリポジトリです。MIT Licenseで公開しています。詳しくは[LICENSE](LICENSE)を確認してください。

## 利用方法

```bash
git clone https://github.com/toma1110/aws-aip-c01-hands-on.git
cd aws-aip-c01-hands-on
```

講義の資料リンクで版が指定されている場合は、リンク先の手順でその版を取得してください。上のコマンドは最新版を取得する例です。実習を始める前に、該当するREADMEで環境、料金、権限、手順を確認します。後片付けは必ず実習の直後に行い、第10章で記録と残存状況を再確認してください。

## 4つの実習

- [第2章 H1：低品質RAGを測定して改善する](sections/s02/h1/README.md) — CloudShellで同じ4問を使って検索条件の有無を比べます。us-east-1、必要な権限、最新料金を事前に確認してください。スクリプトが実習用リソースを削除したら終了コードが0であることと、`cleanup.json`の`residual_count`が0で、確認対象がすべて`absent`であることを確認します。`unknown`は未確認です。すぐには再実行せず、状態を調べてください。
- [第3章 H2：Strands AgentsとMCPで書き込み前の承認を確認する](sections/s03/h2/README.md) — 合成チケットで承認、拒否、時間切れ、重複防止を確認します。Python 3.10以上が必要です。AWSは使わず、専用の状態ファイルを使います。実習直後に専用の状態ファイルを片付け、`remaining: []`を確認してください。
- [第4章 H3：Guardrails・合成PII・IAMで情報漏えい経路を塞ぐ](sections/s04/h3/README.md) — 合成値で保護範囲を比べます。us-east-1のAWSアカウントが必要です。ローカルで模擬確認した後、CloudShellで有料のAWS資源を使います。終了時にスクリプトが削除するGuardrailについて、`cleanup.json`とGuardrails一覧の両方で残存がないことを確認してから、ローカルの生成物を片付けてください。
- [第6章 H4：EvaluationからRegression Gateを作る](sections/s06/h4/README.md) — 固定データで品質、重大ケース、遅延、費用を評価します。Python 3.11以上で実行してください。AWSは不要です。実習直後に今回と同じ出力先だけを片付け、`remaining: []`を確認します。未変更の既知ファイルだけが削除対象です。変更済み・追加ファイルは残るため、内容を確認してください。

H4の手順にある40桁の版番号は、[第42講で使う手順書](https://github.com/toma1110/aws-aip-c01-hands-on/blob/23c8b7242ae9494043c2f8cf6dbd58a1c860019a/sections/s06/h4/README.md) のURLで確認できます。すでにその版を取得した場合は、展開先の `sections/s06/h4` に移動して、Pythonの確認から始めてください。

## 講座の全10章

| 章 | テーマ |
| --- | --- |
| 第1章 | はじめに・[第2講と第3講の演習メモ（任意）](sections/s01/README.md) |
| 第2章 | 基盤モデル・プロンプト・RAG・[第9〜11講の演習と実習](sections/s02/README.md) |
| 第3章 | Agent・Strands・MCP |
| 第4章 | AI安全性・セキュリティ・ガバナンス・[マスキング後の表示とツール実行](sections/s04/README.md) |
| 第5章 | コスト・性能・可観測性・[費用と待ち時間を検算する3問](sections/s05/README.md) |
| 第6章 | 評価・テスト・トラブルシューティング・[H4の手順と実習後の復習](sections/s06/README.md) |
| 第7章 | [試験で迷いやすい比較30選と復習先](sections/s07/README.md) |
| 第8章 | Domain別の知識定着問題100問・[迷った一問の復習メモ](sections/s08/README.md) |
| 第9章 | [模擬試験2回の時間配分と復習メモ](sections/s09/README.md) |
| 第10章 | おわりに・[実習の片付け記録を見直す](sections/s10/README.md) |

各実習の後片付けは実習直後に済ませてください。第10章では、記録を見直し、AWS資源などが残っていないか再確認します。

## 安全上の共通ルール

- 実際の認証情報、個人情報、本番データをサンプルやログへ入れないでください。
- AWS資源を作成する前に、対象Region、最新料金、サービス利用上限、必要権限を各実習READMEで確認してください。
- 後片付けで`unknown`やエラーが出た場合は完了とみなさず、対象を確認してください。所有者や用途が不明な資源を削除しないでください。
