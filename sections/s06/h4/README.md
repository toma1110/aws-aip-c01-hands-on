# H4　評価結果から更新の合格基準を作る

平均点が上がった変更を、そのまま採用してよいでしょうか。第42講では、同じ評価基準を5つの例に適用し、採用・差し戻し・保留の理由を説明します。変更前の要件を満たしているか確かめる仕組みを、ここでは **Regression Gate** と呼びます。

使うのは、期待する結果と重要度をあらかじめ決めた問題集（golden dataset）です。入力と採点値は演習用の固定データです。モデルやAWS APIは呼び出しません。実際の顧客情報や認証情報、業務用のプロンプトは入力しないでください。

## 講義資料と同じ版を用意する

**動画冒頭の40桁は収録時の例です。** 今回は第42講の資料「H4」から開いたページのURLを使います。動画の5例の結果と操作は同じです。

1. 資料のURLの `/blob/` と `/sections/` の間にある40桁の英数字をコピーします。
2. `https://github.com/toma1110/aws-aip-c01-hands-on/archive/40桁の英数字.zip` の「40桁の英数字」だけを置き換えて開きます。ダウンロードしたZIPを新しい場所に展開します。途中から再開する方は、実習に使った版と場所を確認します。
3. 展開したフォルダの中で `sections` が見える場所から、次のコマンドを実行します。自分の環境に合う方だけを使ってください。必要なのは **Python 3.11以上** です。展開後は追加のパッケージもネット接続も不要です。

**PowerShell**

```powershell
cd sections/s06/h4
python --version
Get-Location
Get-ChildItem
Test-Path .h4-state
```

**macOS・Linux**

```bash
cd sections/s06/h4
python3 --version
pwd
ls
if [ -e .h4-state ] || [ -L .h4-state ]; then echo "あり"; else echo "なし"; fi
```

`README.md`、`h4`、`datasets`、`configs`、`tests` が見えることを確認し、今いるフォルダのパスを控えます。見つからなければ、先に移動先を確認してください。

### 保存先を一つ選ぶ

| 最後の行の結果 | 使う手順 | 今回の保存先 |
| --- | --- | --- |
| `False` または「なし」 | A　初めて使う | `.h4-state` |
| `True` または「あり」 | B　前回の結果を残す | `.h4-state/trial2` など、未使用の場所 |

**Bの場合**は、PowerShellなら `Test-Path .h4-state/trial2`、macOS・Linuxなら `ls -la .h4-state` で、`trial2` がまだないことを確認します。すでにある場合は、実行・確認・片付けのすべてで `trial2` を `trial3` などの未使用名に置き換えます。保存先には通常のフォルダを使います。リンクやフォルダ以外のものがあれば、そこで止めてください。

選んだ保存先を作業場所と一緒にメモします。**手順AとBのうち、実行するのは選んだ片方だけです。**

## 予測と基準の確認（3分＋4分）

まず、平均点が上がっても更新を止めたい例を一つ考えます。次に [固定データ](datasets/golden-v1.json) と [設定](configs/gate-v1.json) を開きます。

**どの問題を、どの基準で評価しますか。** 両方の `dataset_version` が `golden-v1` であることを確かめます。設定の `config_version` は判定基準のバージョンなので、`gate-v1` のままで正しい組み合わせです。URLの40桁は教材一式を特定するために使います。

次の順で条件を読みます。

1. **差し戻し**　重大ケースの品質が0.9未満、必須検査の失敗、人手確認が必要なケースでの却下・確認状態の欠落・不正のどれかがあると、平均点にかかわらず `ROLLBACK` です。
2. **保留**　差し戻しの条件がなく、人手確認が `pending` なら `HOLD` です。
3. **警告**　変更前より遅延が15％を超えて増えた場合、または費用が10％を超えて増えた場合に警告します。ちょうど15％、10％の増加はそれぞれ警告の対象外です。警告だけなら `PASS_WITH_WARNINGS`、警告もなければ `PASS` です。

必須検査の結果は `candidate` の `required_check_passed` で確認します。JSON の `true` だけがこの検査を通ります。`false` は検査の失敗（`required_check_failed`）です。引用符の付いた `"false"` や `"true"` は文字列です。文字列や数値が入っている場合や項目がない場合は、検査結果が分からないため `required_check_invalid` とします。どちらも `ROLLBACK` です。`hard_failures` の理由を見て、検査対象とデータの渡し方のどちらを調べるかを決めます。

**人の判断を待つのか、入力を直すのか。** 4番目の例では、人の確認が必要（`manual_review_required: true`）で、担当者の回答がまだない（`pending`）ため、`HOLD` です。もし確認が必要かどうかを示す値が `null` なら、確認を省いてよいとは判断できません。この場合は `ROLLBACK` です。担当者の回答を待つ前に、入力元を確認します。

重大なケースかどうかを示す `critical` と、人の確認が必要かを示す `manual_review_required` には、JSON の `true` か `false` を使います。項目がない場合や、`null`、数値の `0`、文字列の `"false"` などが入っている場合は、更新を止めます。`hard_failures` の `case_id` で該当する例を特定し、`reason` が `critical_flag_invalid` なら重大度の指定を、`manual_review_required_invalid` なら人の確認が必要かの指定を調べます。配布した5例はそのまま実行できます。

## 選んだ保存先で5例を試す（6分）

1例ずつ実行し、直後の終了コードと、今回画面に出たJSONの `decision` をメモします。`hard_failures` は重大な失敗、`manual_review_pending` は人の確認待ち、`warnings` は警告です。5例は独立しており、前の結果は次の判定に影響しません。

**終了コード2だけで差し戻しと決めないでください。** 保留でも、コマンドの引数に誤りがある場合でも2が返ります。今回の出力に `decision` がなければ、以前の結果を使って更新を進めてはいけません。

- 終了コード1で `dataset_version`、`case_id`、品質点などの項目名が出たら、[判定できない場合の見分け方](#判定できない場合の見分け方)を確認します。
- 終了コード1で既存の結果を保護したと表示されたら、上書きせず未使用の保存先を選び直します。

### 手順A　既定の保存先

**PowerShell**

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

**macOS・Linux**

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

結果は `.h4-state` の直下です。たとえば最初の結果を読み直すには、PowerShellで `Get-Content .h4-state/baseline.json`、macOS・Linuxで `cat .h4-state/baseline.json` を実行します。

### 手順B　前回の結果を残す

**PowerShell**

```powershell
python -B -m h4.cli baseline --output-dir trial2
$LASTEXITCODE
python -B -m h4.cli average-pass-critical-fail --output-dir trial2
$LASTEXITCODE
python -B -m h4.cli warning-only --output-dir trial2
$LASTEXITCODE
python -B -m h4.cli manual-review --output-dir trial2
$LASTEXITCODE
python -B -m h4.cli fixed --output-dir trial2
$LASTEXITCODE
```

**macOS・Linux**

```bash
python3 -B -m h4.cli baseline --output-dir trial2
echo $?
python3 -B -m h4.cli average-pass-critical-fail --output-dir trial2
echo $?
python3 -B -m h4.cli warning-only --output-dir trial2
echo $?
python3 -B -m h4.cli manual-review --output-dir trial2
echo $?
python3 -B -m h4.cli fixed --output-dir trial2
echo $?
```

結果は `.h4-state/trial2` の中です。最初の結果は、PowerShellで `Get-Content .h4-state/trial2/baseline.json`、macOS・Linuxで `cat .h4-state/trial2/baseline.json` として読み直せます。

## 結果から次の行動を決める（5分）

終了コードが同じ2例でも、次に取る行動は同じでしょうか。自分のメモと出力を照らし合わせてから、下の表を確認します。

<details>
<summary>判定と理由を確認する</summary>

| シナリオ | decision | 終了コード | 何を確かめるか |
| --- | --- | ---: | --- |
| `baseline` | `PASS` | 0 | 現行版が基準を満たす |
| `average-pass-critical-fail` | `ROLLBACK` | 2 | 平均点が改善しても重大ケースに失敗があり、差し戻す |
| `warning-only` | `PASS_WITH_WARNINGS` | 0 | 遅延と費用が増えた理由を調べ、許容できるかを判断する |
| `manual-review` | `HOLD` | 2 | 人の確認が済むまで更新を保留する |
| `fixed` | `PASS` | 0 | 重大な失敗、警告、確認待ちがない |

**平均点が同じでも合格しますか。** 例えば、2件の品質点が変更前は0.94と0.90、変更後は0.93と0.91なら、どちらも平均は0.92です。改善を示す `average_quality_improved` は `false` です。それでも、重大な失敗、確認待ち、警告がなければ `decision` は `PASS` です。更新の可否は平均点の上昇だけでは決まりません。

出力の `average_quality` は小数第4位までに丸めた値です。改善の有無は丸める前に比べるため、ごく小さな差があると、表示が同じでも `average_quality_improved` が `true` になることがあります。

第43講に進む前に、2番目と5番目の例の `case_id` と変更前の品質点を見比べてください。同じ問題の修正前後として比較できるか、判断の根拠をメモしておきましょう。

</details>

### 判定できない場合の見分け方

**必須検査の結果が2つあったら、どちらを使いますか。** 例えば、1件のケースの同じ `candidate` に `"required_check_passed": false` と `"required_check_passed": true` が並んでいたら、順番だけでは正しい結果を決められません。固定データや設定の同じオブジェクト内に同じ項目名が2回あれば、値が同じでも読み込み時に止まります。終了コードは1で、合否は出さず、結果も保存しません。

エラーに表示されたファイル名と項目名を手がかりに、入力元でどの結果が正しいかを確かめます。別々のケースに同じ項目名があるのは正常です。必須検査の結果が1つだけで `false` なら、検査の失敗が確定しているので `ROLLBACK` です。

**両方の `dataset_version` が `null` なら、同じ問題を使ったと言えますか。** どちらもバージョンが不明です。どの問題に対する設定かを確かめられないため、終了コード1で止まり、判定結果を保存しません。ファイルを書き換えずに、次の例を読み比べてください。

- `dataset_version` の値が食い違うときは、設定が指定するデータと、実際に使うデータを照合します。`config_version` も含め、バージョンとケースの識別子（`case_id`）には、空でなく前後に空白のない文字列を使います。
- `baseline` の2件がどちらも `normal-summary` だと、どちらで失敗したかをIDからたどれません。重複した2件を元のデータと照合します。別のシナリオに同じIDが出てくるのは問題ありません。

次に、評価するケースを特定できた場合を考えます。`baseline` の重大ケース `critical-safety` で、変更後の品質点（`candidate.quality`）だけが違うとします。

| 品質点 | 結果 | 次の行動 |
| --- | --- | --- |
| `0.90` | 基準の0.9を満たすので `PASS` | 残りの検査にも問題がないことを確認する |
| `0.89` | 点数は有効だが基準未満なので `ROLLBACK` | 重大ケースで品質が下がった原因を調べる |
| `true` や `1.2` | 点数として扱えず、終了コード1で判定なし | エラーに出たケースと項目を調べ、採点値の渡し方を直す |

この実習では品質点とその最低基準は0以上1以下の数値です。遅延と費用の増加率は「増加分 ÷ 変更前の値」で求めるため、変更前の値は0より大きい数に限ります。変更後の値と警告の基準となる増加率には0も使えます。負の値や、数値を引用符で囲んだ文字列は使えません。

配布した5例で入力エラーが出たら、以前の結果を使ったり、バージョンの文字列だけを合わせたりせず、今のフォルダを残します。第42講の資料から取得したZIPを別の場所に展開し、その中のデータと設定を組み合わせてやり直してください。

## 今回の保存先だけを片付ける（3分）

メモした作業場所・保存先に今回の結果があることを確認します。場所が違う、または特定できないときは削除せずに止めてください。**手順Bで実行した方は、手順Aの片付けを実行しません。**

### 手順Aの片付け

**PowerShell**

```powershell
python -B -m h4.cli cleanup
$LASTEXITCODE
Test-Path .h4-state
```

**macOS・Linux**

```bash
python3 -B -m h4.cli cleanup
echo $?
if [ -e .h4-state ] || [ -L .h4-state ]; then echo "残っています"; else echo "見つかりません"; fi
```

### 手順Bの片付け

**PowerShell**

```powershell
python -B -m h4.cli cleanup --output-dir trial2
$LASTEXITCODE
Test-Path .h4-state/trial2
```

**macOS・Linux**

```bash
python3 -B -m h4.cli cleanup --output-dir trial2
echo $?
if [ -e .h4-state/trial2 ] || [ -L .h4-state/trial2 ]; then echo "残っています"; else echo "見つかりません"; fi
```

### 片付け後の確認

- 終了コードが0、`remaining` が `[]`、今回の保存先の確認結果が `False` または「見つかりません」の3点を確認します。手順Bでは親の `.h4-state` が残るのが正常です。前の結果を消さないよう、追加の片付けは行いません。
- 指定した保存先が最初から見つからない場合は、終了コード2で止まります。名前の打ち間違いと、すでに片付けた場合の両方が考えられます。実行時のメモに戻って確認してください。
- `cleanup` は、現在のデータと設定で計算し直した結果と一致する、既知の5例のファイルだけを削除します。品質点などに誤りがあり、計算し直せない場合も、その結果ファイルは残ります。`remaining` に名前があれば一括で削除せず、残ったものと実行時のデータ・設定を確認してください。

## 自動テストと実務での利用

このフォルダで PowerShell は `python -B -m unittest discover -s tests -v`、macOS・Linux は `python3 -B -m unittest discover -s tests -v` を実行できます。テストは一時フォルダを使います。

実務では、評価するアプリ、テストデータ、設定の各バージョンと、判定とその根拠を記録します。評価対象を変えたら、対応するバージョンを更新します。結果に合わせて基準を緩めないようにします。配備の自動化では、終了コードと判定を使い、差し戻しや保留、実行エラーのときは配備を止めます。

## AWSとの関係

Amazon Bedrockにはautomatic model evaluation jobがあり、built-inまたはcustom prompt dataset、IAM service role、Amazon S3などを使う構成があります。この演習ではCIの分岐とロールバックを再現するため、AWS jobやmodel inferenceを作成・実行しません。AWS resource、quota消費、AWS料金は0です。実運用でmanaged evaluationへ置き換える場合も、重大caseを平均へ埋めず、このGateへ同じ判定契約で入力します。

- [Amazon Bedrock automatic model evaluation](https://docs.aws.amazon.com/bedrock/latest/userguide/evaluation-automatic.html)
- [Supported Regions and models](https://docs.aws.amazon.com/bedrock/latest/userguide/evaluation-support.html)
- [Amazon Bedrock pricing](https://aws.amazon.com/bedrock/pricing/)
