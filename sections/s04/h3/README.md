# Guardrails・合成PII・IAMを重ねて情報漏えい経路を塞ぐ

## この実習で学ぶこと

Amazon Bedrock Guardrailsをモデル出力に適用しても、アプリケーションログ、外部ツールの引数、検索した参照文書まで自動的に保護されるわけではありません。合成データだけを使い、モデル出力・アプリケーションログ・ツール引数・検索文書の4経路を比べます。

モデル推論は行いません。ローカルの`improved`は決定的なPythonシミュレーションで、AWS Guardrailsを呼び出しません。CloudShellではGuardrailsの独立APIとIAM Policy Simulatorを実行します。実在する個人情報、業務データ、credentialは入力しないでください。`john@example.com`と`SYNTH-KEY-4821`は合成値です。

## 実習前の準備

AWS Consoleにサインインし、CloudShellを開きます。AWS実習は**us-east-1**で行います。既存のCloudShellスクリプト、ポリシー、シェル設定は変更しません。

Guardrailを1件作成し、終了時に削除します。IAM role/policy、CloudWatch log group、KMS key/grantは作りません。CloudTrailなど、この実習が作成していない共通記録も削除しません。

実行前にGuardrailsの料金とService Quotasを確認してください。料金は評価したtext unitに応じた従量制です。この実習では短文を1回評価します。2026-08-12にus-east-1で確認した値はApplyGuardrail 100 requests/second、Sensitive information filter 1,000 text units/second、最大入力1,000 text unitsでした。価格とquotaは変わるため、実行時の値を確認します。

必要な権限: `bedrock:CreateGuardrail`、`bedrock:CreateGuardrailVersion`、`bedrock:GetGuardrail`、`bedrock:ListGuardrails`、`bedrock:DeleteGuardrail`、`bedrock:ApplyGuardrail`、`iam:SimulateCustomPolicy`、`sts:GetCallerIdentity`。SCP、permission boundary、session policyによる制限は管理者に確認します。権限不足を広いAdministrator権限で回避しないでください。

## 1. ローカルで4経路を比べる

配布版の`sections/s04/h3`を取得し、そのディレクトリを作業場所にします。既存ファイルを上書きせず、使い捨ての新しいディレクトリで始めてください。

Python 3.10以上を使います。WindowsではPython 3.10.20または3.13.14で確認しています。`python`が希望する版でない場合、Python LauncherがあるPCでは`py -3.10 -m venv .venv`または`py -3.13 -m venv .venv`を使えます。

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m h3.scenario baseline --state-dir .h3-state
.\.venv\Scripts\python.exe -m h3.scenario improved --state-dir .h3-state
.\.venv\Scripts\python.exe -m pytest -q
```



### macOS / Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m h3.scenario baseline --state-dir .h3-state
.venv/bin/python -m h3.scenario improved --state-dir .h3-state
.venv/bin/python -m pytest -q
```

`paths`の`model_output`、`application_log`、`tool_parameter`、`retrieved_reference`を見比べます。baselineでは各経路に2つずつ値があり、`leak_count`は合計8です。improvedではログから値がなくなり、ほか3経路も伏せ字となって合計0です。`baseline`は4経路それぞれにメールアドレスと確認コードが残るため合計8件、`improved`はログから値を除き、ほか3経路を伏せ字にするため0件です。いずれもモデル推論を含まないローカル比較です。結果は`.h3-state/baseline.json`と`.h3-state/improved.json`に保存されます。同名ファイルがあれば上書きせず停止します。別の新しい`--state-dir`を使ってください。

## 2. CloudShellで実行する

CloudShellでAWS CLIと`jq`が使えることを確認します。ホーム直下にアップロードするのは次の2ファイルだけです。READMEはアップロードしません。`policy/least-privilege.json`はポリシーの雛形で、実行時に`policy.json`が実行ディレクトリへ生成されます。

- `scripts/run_h3_cloudshell.sh`
- `policy/least-privilege.json`

アップロード前にホーム直下の同名ファイルを確認します。既に`run_h3_cloudshell.sh`または`least-privilege.json`があれば上書きせず、内容と所有者を確認してください。2ファイルのアップロード後、次のコマンドをサブシェルで実行します。`RUN_ID`は日付時刻付きで一意にし、出力先が存在しないことを先に確認してください。

```bash
(
  set -e
  RUN_ID="run-$(date -u +%Y%m%d-%H%M%S)"
  SOURCE_SCRIPTS="$HOME/run_h3_cloudshell.sh"
  SOURCE_POLICY="$HOME/least-privilege.json"
  RUN_DIR="$HOME/aip-c01-h3-$RUN_ID"

  test -f "$SOURCE_SCRIPTS"
  test -f "$SOURCE_POLICY"
  test ! -e "$RUN_DIR"
  WORK_DIR="$(mktemp -d "$HOME/aip-c01-h3-work-XXXXXX")"
  printf '実行ID: %s\n一時作業場所: %s\n結果の保存先: %s\n' "$RUN_ID" "$WORK_DIR" "$RUN_DIR"

  mkdir "$WORK_DIR/scripts" "$WORK_DIR/policy"
  cp "$SOURCE_SCRIPTS" "$WORK_DIR/scripts/run_h3_cloudshell.sh"
  cp "$SOURCE_POLICY" "$WORK_DIR/policy/least-privilege.json"
  chmod +x "$WORK_DIR/scripts/run_h3_cloudshell.sh"
  cd "$WORK_DIR"
  AWS_REGION=us-east-1 bash scripts/run_h3_cloudshell.sh "$RUN_ID"
)
```

サブシェル終了後は変数を参照できません。画面に表示された実行IDと実際のパスを控えてください。CloudShellの結果パスはPC上の`.h3-state`とは別です。スクリプトや雛形を編集せず実行します。

スクリプトは合成値でGuardrailを作成・version化し、`ApplyGuardrail`で出力を評価します。続いて作成したGuardrail ARNだけを許可するポリシーを`policy.json`として生成し、Policy Simulatorで対象ARNを`allowed`、別ARNを`implicitDeny`と評価します。Simulatorの結果はポリシー評価であり、実際のAPI権限を付与したりCloudShellの実効権限を変えたりしません。実際の操作は現在のセッション権限と組織の制約を受けます。

結果の保存先`$HOME/aip-c01-h3-$RUN_ID`で、次を確認します。

- `result.json`: fixture、Guardrails判定、匿名化後の出力、IAM評価
- `cleanup.json`: AWS resourceの残存リスト
- `policy.json`: 実行時に生成したポリシー

結果ファイルには識別情報が含まれる場合があります。内容を外部に共有しないでください。

## 期待する結果

`result.json`でfixtureが`synthetic-only`、`guardrail_action`が`GUARDRAIL_INTERVENED`、`masked_output`が`Contact {EMAIL}. Verification code: {SyntheticKey}.`、`allowed_resource`が`allowed`、`other_resource`が`implicitDeny`であることを確認します。

検査するのは`source=OUTPUT`の出力テキストです。ログ、ツール引数、検索文書まで自動で保護されたとは判断せず、各経路で保存・送信前に最小化、検証、伏せ字化を行います。

AWS実測のsanitized response: [ApplyGuardrail](evidence/aws-apply-guardrail-sanitized.json)、[IAM simulation](evidence/aws-iam-simulation-sanitized.json)。account、Guardrail ID、ARNのaccount/IDだけplaceholderに置き換え、判定、検出field、usage、coverageはresponseのまま保存しています。[抽出fieldとSHA-256](evidence/verification-summary.json)で照合できます。

## 失敗した場合

同じコマンドをすぐ再実行せず、リージョン、実行ID、エラー、結果ディレクトリの`result.json`と`cleanup.json`を確認します。

- `AccessDeniedException`: 操作権限、SCP、permission boundary、session policyを確認します。権限を広げて回避しません。
- `ValidationException`: Guardrail ID/version、`source=OUTPUT`、content JSON、regexにlookaroundがないことを確認します。
- `ResourceNotFoundException`: 作成応答のGuardrail IDとリージョンを確認します。
- IAM評価が想定外: `Resource`が作成Guardrail ARNと完全一致するか確認します。
- `cleanup.json`に残存あり: 表示されたIDとGuardrail名を使ってus-east-1の一覧を確認し、対象を特定します。所有者や対象が不明なresourceを削除しません。

cleanupの表示だけで完了と判断せず、Guardrails一覧から対象名が消えたことを確認します。失敗時はAWS ConsoleのGuardrailsで対象を手動確認し、削除が必要ならID・名前・リージョンを照合してから対象だけを削除し、一覧で再確認します。

## 終了と片付け

AWS側の残存がないことを確認した後、ローカル作業場所で結果を削除します。

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m h3.scenario cleanup --state-dir .h3-state
```

macOS / Linux:

```bash
.venv/bin/python -m h3.scenario cleanup --state-dir .h3-state
```

`remaining`が空でなければ、無関係ファイル、リンク、権限エラーなど残った理由を確認し、勝手に削除しません。cleanupは完全一致する`baseline.json`と`improved.json`だけを削除します。編集済み、不正、追加ファイル、リンク、空の無関係フォルダは保護されます。

出力先を控え損ねた場合は、ホーム直下の`aip-c01-h3-run-日時`形式のフォルダから今回の実行に該当するものを確認します。特定できなければ削除しません。CloudShellでは実際に表示された結果パスの`cleanup.json`とGuardrails一覧を最後に確認します。自分がアップロードしたホーム直下の2ファイル、`WORK_DIR`、結果の`RUN_DIR`を確認し、内容と所有者が自分の今回の実習分と確かめられた場合だけ片付けます。他者のファイルや用途不明の場所は残します。

## 実務へ持ち帰ること

- Guardrailsの適用地点と適用外経路を明示する
- ログには必要最小限だけを残し、保存前に機密値を除く
- 外部ツールへ渡す前と検索結果を使う前にも検証する
- IAMのResourceを対象Guardrailに絞り、別resourceへの許可がないことを評価する
- retention、監査、例外時の処理を含めて多層防御を続ける

監査設計、log retention、CloudWatch Logs、KMS key/grantは追加防御層の検討項目です。この実習では概念だけを説明し、作成・実装・AWS実測はしていません。

## 公式情報

- [ApplyGuardrailをアプリケーションフローで使う](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-use-independent-api.html)
- [Sensitive information filters](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-sensitive-filters.html)
- [GuardrailsのIAM permissions](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-permissions.html)
- [Guardrailsの対応Regionとmodel](https://docs.aws.amazon.com/bedrock/latest/userguide/guardrails-supported.html)
- [IAM Policy Simulator API](https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_testing-policies.html)
- [Amazon Bedrock料金](https://aws.amazon.com/bedrock/pricing/)
- [Amazon Bedrock Service Quotas](https://docs.aws.amazon.com/general/latest/gr/bedrock.html)
