# EvaluationからRegression Gateを作る

## この演習でできるようになること

生成AIの変更を平均値だけで承認すると、少数でも重大な失敗を見逃します。この演習では、版を固定した合成golden datasetを使い、品質・遅延・コストを比較しながら、重大ケース、警告、人手確認を分けて扱うRegression Gateを作ります。

- **golden dataset**: 期待する結果と重要度をあらかじめ決め、変更前後を同じ条件で比べる問題集です。
- **固定テストデータ**: 演習を何度実行しても同じ結果になる、合成した入力と採点値の一式です。
- **Regression Gate**: 変更後も以前の要件を満たすか調べ、公開を進めるか止めるか決める関門です。

実モデルやAWS APIは呼びません。評価値は学習用の決定的な固定テストデータで、モデル品質の実測値ではありません。実在人物の情報、本番用プロンプト、認証情報、秘密情報は入力しないでください。

## 配布版を取得して実行場所へ移動

1. 講義資料リンクのURLにある`/blob/<40桁の英数字>/`を確認します。この40桁が教材の版を示します。
2. URLを `https://github.com/toma1110/aws-aip-c01-hands-on/archive/40桁の英数字.zip` の形にして開きます。山括弧`<>`は付けず、40桁の部分だけを置き換えます。その版のリポジトリ全体をZIPで取得して展開します。以降はネット接続なしで進められます。
3. 展開したリポジトリのルートで、`cd sections/s06/h4`を実行します。ここに`README.md`、`h4`、`datasets`、`configs`、`tests`があることを確認します。
4. Python 3.11以降を確認します。

PowerShell:

```powershell
python --version
Get-Location
Get-ChildItem
```

macOS / Linux:

```bash
python3 --version
pwd
ls
```

`Python 3.11`以上が表示されることを確認します。`h4`、`datasets`、`configs`、`tests`が見えない場合は、まだ演習ディレクトリにいません。そこへ移動してから実行します。追加package、AWS account、network接続は不要です。`PYTHONPATH`の変更も不要です。

## Gateの判断

- **hard gate**: 重大ケースの品質が0.9未満、必須検査の失敗、または人手確認が却下・欠落・不正なら、平均値が改善しても`ROLLBACK`します。
- **警告**: 遅延が15%を超えて増えたとき、または費用が10%を超えて増えたときに表示します。それだけでは`ROLLBACK`しません。
- **人手確認**: 人手確認が`pending`で、重大な失敗がないときだけ`HOLD`します。
- すべてを満たせば`PASS`、警告だけなら`PASS_WITH_WARNINGS`です。

`datasets/golden-v1.json`と`configs/gate-v1.json`は同じ版として扱います。評価対象を変えたときはdataset versionを上げ、旧版との比較可能性を保ちます。

## 実行する5つのscenario

各scenarioは同じ初期固定テストデータから独立して計算されます。前の実行結果は次の判定に影響しません。1つずつ実行し、JSONの`decision`、`hard_failures`、`warnings`、`manual_review_pending`を読んでから次へ進みます。

PowerShellでは、各コマンドの直後に`$LASTEXITCODE`を確認してください。

```powershell
python -B -m h4.cli baseline
$LASTEXITCODE
python -B -m h4.cli average-pass-critical-fail
$LASTEXITCODE
python -B -m h4.cli warning-only
$LASTEXITCODE
python -B -m h4.cli manual-review
$LASTEXITCODE
python -B -m h4.cli fixed
$LASTEXITCODE
```

macOS / Linuxでは、各コマンドの直後に`echo $?`を実行します。

```bash
python3 -B -m h4.cli baseline
echo $?
python3 -B -m h4.cli average-pass-critical-fail
echo $?
python3 -B -m h4.cli warning-only
echo $?
python3 -B -m h4.cli manual-review
echo $?
python3 -B -m h4.cli fixed
echo $?
```

各scenarioの結果は`.h4-state/<scenario>.json`に保存されます。

| scenario | `decision` | 終了コード | 確認点 |
| --- | --- | ---: | --- |
| `baseline` | `PASS` | 0 | 現行版が基準を満たす |
| `average-pass-critical-fail` | `ROLLBACK` | 2 | 平均品質が改善しても重大caseが失敗する |
| `warning-only` | `PASS_WITH_WARNINGS` | 0 | 遅延・コスト警告がありhard failureはない |
| `manual-review` | `HOLD` | 2 | 人手確認がpending |
| `fixed` | `PASS` | 0 | hard failure、警告、未確認がない |

`PASS`と`PASS_WITH_WARNINGS`は終了コード0、`ROLLBACK`と`HOLD`は2です。CLIがパス不正などのusage errorを返す場合は終了コード2となるため、終了コードだけで判定せず、JSONの`decision`を必ず確認します。CIではCLI終了コードを使って配備処理を止められます。`hard_failures`、`warnings`、`manual_review_pending`を記録ファイルとして保存し、ロールバック対象の変更versionとdataset/config versionも記録します。

## 21分の活動

1. **予測（3分）**: `average-pass-critical-fail`で平均値だけを見て公開できるか考えます。
2. **閾値確認（4分）**: `configs/gate-v1.json`の閾値を読みます。重大ケース品質0.9未満はhard gate、遅延増加15%超と費用増加10%超は警告です。
3. **実行と観察（6分）**: 上の5 scenarioを順に実行し、各JSONと終了コードを確認します。
4. **判断（5分）**: 平均改善でもロールバックする理由、警告だけなら進める理由、人手確認で止まる理由をJSONから説明します。
5. **cleanup（3分）**: 結果を読み終えてから、次の片付け手順を実行します。

## 結果を確認した後の片付け

cleanupはscenarioを実行したときと同じ作業ディレクトリ、同じ`--output-dir`指定で実行します。既定の出力先なら引数なしです。

PowerShell:

```powershell
python -B -m h4.cli cleanup
$LASTEXITCODE
```

macOS / Linux:

```bash
python3 -B -m h4.cli cleanup
echo $?
```

`remaining: []`を確認します。片付けの際は、現在のデータと設定で計算し直した結果とファイルの内容を比べます。データや設定の版を変えた場合、以前の正しい結果も一致せず残ることがあります。元の版と保存内容を確かめ、必要なファイルはそのまま保管してください。cleanupは既知の5つのscenario結果のうち未改変のファイルだけを削除します。自分で追加したファイルやフォルダ、変更したファイル、リンクは残して`remaining`に表示します。既知ファイルがすべて片付き、出力先が空になった場合だけ、その出力先ディレクトリも削除されます。出力先を独自に指定した場合は、cleanupにも同じ指定を渡してください。

`--output-dir`には、相対名なら`.h4-state`内の場所を指定できます。親ディレクトリ、演習ルート外、リンクなどの不正なパスはusage error（終了コード2）になります。既存ファイルがあれば上書きせず終了コード1で止まります。既存の結果を守るため、内容を確認してから実行先を選んでください。

## テストと別の出力先での再実行

PowerShell:

```powershell
python -B -m unittest discover -s tests -v
python -B -m h4.cli baseline --output-dir trial2
$LASTEXITCODE
python -B -m h4.cli cleanup --output-dir trial2
$LASTEXITCODE
```

macOS / Linux:

```bash
python3 -B -m unittest discover -s tests -v
python3 -B -m h4.cli baseline --output-dir trial2
echo $?
python3 -B -m h4.cli cleanup --output-dir trial2
echo $?
```

結果を確認した後にだけcleanupを実行し、`remaining: []`を確認します。

## 想定と異なる場合

- `dataset_version mismatch`: datasetとconfigを同じ版へ戻します。都合よく閾値を下げません。
- 平均値が同じなのに結果が違う: `critical`と`required_check_passed`を確認します。
- 遅延・コストだけ悪化した: 警告の根拠を確認し、許容するなら人間が変更理由を記録します。
- 人手確認が残る: reviewerが対象caseを確認し、固定テストデータの`manual_review_status`を`approved`または`rejected`として新しいversionに記録します。
- cleanup後に`remaining`がある: 表示された項目は保護されて残っています。内容を確認してから必要なものだけ個別に扱います。

## AWSとの関係

Amazon Bedrockにはautomatic model evaluation jobがあり、built-inまたはcustom prompt dataset、IAM service role、Amazon S3などを使う構成があります。この演習ではCIの分岐とロールバックを再現するため、AWS jobやmodel inferenceを作成・実行しません。AWS resource、quota消費、AWS料金は0です。実運用でmanaged evaluationへ置き換える場合も、重大caseを平均へ埋めず、このGateへ同じ判定契約で入力します。

- [Amazon Bedrock automatic model evaluation](https://docs.aws.amazon.com/bedrock/latest/userguide/evaluation-automatic.html)
- [Supported Regions and models](https://docs.aws.amazon.com/bedrock/latest/userguide/evaluation-support.html)
- [Amazon Bedrock pricing](https://aws.amazon.com/bedrock/pricing/)
