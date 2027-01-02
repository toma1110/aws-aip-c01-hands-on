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

講義資料URLの`tree/`の後にある40桁をコピーし、次のURLの`COMMIT`部分に置き換えてZIPを取得します。

`https://github.com/toma1110/aws-aip-c01-hands-on/archive/COMMIT.zip`

ZIPを新しい空のフォルダへ展開し、その中の`sections/s04/h3`を作業場所にします。既存フォルダへ重ねて展開しません。PCのローカル実習にはZIP内の一式を使います。

Python 3.10以上を使います。WindowsではPython 3.10.20または3.13.14で確認しています。`python`が希望する版でない場合、Python LauncherがあるPCでは`py -3.10 -m venv .venv`または`py -3.13 -m venv .venv`を使えます。

### 作業場所を確かめる

今回展開した `sections/s04/h3` でターミナルを開き、自分のOSの欄だけを実行します。ターミナルを開き直したときも、まずここで確認します。

**Windows PowerShell**

```powershell
(Get-Location).Path
Get-ChildItem -Name
```

**macOS / Linux**

```bash
pwd -P
ls -1
```

最初のコマンドで、今回の展開先から `sections/s04/h3`（Windowsでは `sections\s04\h3`）までのパスを確認します。続く一覧に `h3` フォルダと `requirements.txt` があることも確認します。違う場所なら、そこに何も作らず、今回の実習フォルダで開き直します。

### 初回の準備

PCで使うOSの欄だけを実行します。コマンドが失敗したら次へ進む前に原因を確認してください。同じ作業場所でもう一度比較するときは、作成済みの仮想環境を使い、「今回の保存先を選ぶ」から始めます。

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Ubuntuで仮想環境の作成時に `ensurepip is not available` と表示されたら、そのPythonに対応するvenvパッケージが必要な場合があります。途中まで作られた `.venv` は使わず、仮想環境を作成できるPython 3.10以上を用意して、ZIPを別の新しい場所に展開してからやり直してください。

### 今回の保存先を選ぶ

**比較を始めるたびに一度だけ**、次の手順で未使用の保存先を選びます。初回は `.h3-state`、そこに前の結果があれば `.h3-state/trial2`、さらに使用済みなら `.h3-state/trial3` と順に探します。`.h3-state` がファイルやリンクのとき、または自分の実習用フォルダか確かめられないときは、ここで止めてください。元の場所には触れず、別の場所にZIPを展開して始めます。

**Windows PowerShell**

```powershell
$H3State = '.h3-state'
$trial = 1
while (Test-Path -LiteralPath $H3State) {
    $trial++
    $H3State = ".h3-state/trial$trial"
}
(Get-Location).Path
$H3State
```

**macOS / Linux**

```bash
H3_STATE=.h3-state
trial=1
while [ -e "$H3_STATE" ] || [ -L "$H3_STATE" ]; do
    trial=$((trial + 1))
    H3_STATE=".h3-state/trial$trial"
done
pwd -P
printf '%s\n' "$H3_STATE"
```

**最後に表示された2行をセットでメモします。**

1. 作業場所のフルパス（ドライブ名または先頭の `/` から末尾の `h3` まで）
2. その中の保存先（`.h3-state` や `.h3-state/trial2` など、表示されたとおりの名前）

例えば、昨日と今日でZIPを別々の場所に展開すると、どちらでも保存先が `.h3-state` になり、結果のファイル名も同じです。どちらの結果かは1行目で見分けます。

今回の作業場所で保存先が未使用であることを確認し、片付けまで同じターミナルを開いたままにします。対策前と対策後の実行の間や、片付けの前に保存先を選び直さないでください。

### 保護の前後を比較する

**Windows PowerShell**

```powershell
if ([string]::IsNullOrWhiteSpace($H3State)) {
    Write-Warning '先に保存先を選んでください。'
} else {
    .\.venv\Scripts\python.exe -m h3.scenario baseline --state-dir "$H3State"
    if ($LASTEXITCODE -eq 0) {
        .\.venv\Scripts\python.exe -m h3.scenario improved --state-dir "$H3State"
        if ($LASTEXITCODE -eq 0) { .\.venv\Scripts\python.exe -m pytest -q }
    }
}
```

**macOS / Linux**

```bash
if [ -n "${H3_STATE:-}" ]; then
    .venv/bin/python -m h3.scenario baseline --state-dir "$H3_STATE" &&
        .venv/bin/python -m h3.scenario improved --state-dir "$H3_STATE" &&
        .venv/bin/python -m pytest -q
else
    printf '%s\n' '先に保存先を選んでください。'
fi
```

#### どちらも `"pass": true` なのはなぜか

`pass` は、検出した件数がその段階で想定した件数と一致したかを示します。**対策前は8件残っているときに `true` になります。** 残っている件数は `leak_count` で、どこに残っているかは `paths` で確かめます。

| 実行した処理 | `leak_count` | `pass` | 確認すること |
| --- | ---: | --- | --- |
| `baseline`（対策前） | 8 | `true` | 4経路のそれぞれにメールアドレスと確認コードが1つずつ残っています。 |
| `improved`（対策後） | 0 | `true` | ログからは両方の値が消え、ほかの3経路では伏せ字に変わっています。 |

まず、`paths` の `application_log` を前後で比べてください。次に `model_output`、`tool_parameter`、`retrieved_reference` で、元の値がそれぞれ `{EMAIL}` と `{SYNTHETIC_KEY}` に置き換わったかを見ます。

この0件は、PCで使った合成データの2種類の値が、この4経路で検出されなかったという結果です。ここではモデル推論もAWSのGuardrailsの呼び出しも行っていません。

選んだ場所に `baseline.json` と `improved.json` ができます。例えば `.h3-state/trial2` を使った場合は、その中の2件を見てください。同名のファイルがあれば上書きせずに停止します。その場合は前のファイルを今回の結果として使わず、「今回の保存先を選ぶ」に戻り、両方を新しい場所で実行します。

## 2. CloudShellで実行する

すでに実行IDが表示された後に中断した場合は、先に「失敗した場合」で前回の結果と後片付けを確認してください。

### アップロード前にホームを確認する

`us-east-1` のCloudShellでBashを使います。VPC環境のCloudShellではファイルをアップロードできません。「アクション」に「ファイルのアップロード」が見つからない場合は、利用中の環境を確認してください。

次のブロックをまとめて貼り付けます。ホームに同じ名前のファイルやフォルダ、リンクがあるかを調べるだけです。

```bash
(
  cd -- "$HOME" || exit 1
  for name in run_h3_cloudshell.sh least-privilege.json; do
    if [[ -e "$name" || -L "$name" ]]; then
      printf '停止：%s はすでにあります。上書きしないでください。\n' "$name"
      exit 1
    fi
  done
  printf '同名のファイルはありません。\n'
)
```

| PCで選ぶファイル | CloudShellでの名前 |
| --- | --- |
| [実行スクリプト](scripts/run_h3_cloudshell.sh) | `run_h3_cloudshell.sh` |
| [ポリシーのひな形](policy/least-privilege.json) | `least-privilege.json` |

**アップロードするファイル**　PCで展開した `sections/s04/h3` の `scripts` と `policy` から、それぞれのファイルを選びます。個別に取得する場合は、表のリンク先で「Download raw file」を使います。ファイル名や改行（LF）は変えません。画面のコードをコピーして保存したり、READMEやZIPをアップロードしたりしないでください。

- **「同名のファイルはありません」と出た場合**　表の2点だけを、CloudShellの「アクション」→「ファイルのアップロード」からホーム直下に1点ずつ置きます。上書きの確認が出たらキャンセルします。
- **「停止」と出た場合**　上書きしません。自分がこの実習で置いた通常のファイルが2点ともそろい、使用中でなければ、再アップロードせず次の照合に進めます。片方しかない場合は、自分のもので使用中でないと確認できたファイルだけを別の場所に保管し、もう一度ホームを確認します。フォルダやリンクがある場合、所有者や用途が分からない場合は、移動や削除をせずに止めます。

### 2ファイルを照合してから実行する

AWS CLIと `jq` を使用します。次のブロックは、最初に2点の中身が配布版と一致するかをSHA-256で確認します。両方が `OK` で構文にも問題がなければ、続けてAWSの操作に進みます。**実行前にアカウント、リージョン、料金、利用上限を確認し、最後の `)` までまとめて貼り付けます。**

```bash
(
  set -euo pipefail
  cd -- "$HOME"
  for name in run_h3_cloudshell.sh least-privilege.json; do
    if [[ ! -f "$name" || -L "$name" ]]; then
      printf '停止：%s がないか、通常のファイルではありません。\n' "$name" >&2
      exit 1
    fi
  done
  LC_ALL=C sha256sum --check <<'SHA256'
e6198180cbc9f6e3e0fb9796454f6e99d0d6d532cc0e0ed0760f612a222e349a  run_h3_cloudshell.sh
754d41ee86239fe401dc087790aaaddb31106c28bc68ee6a1b2362d213f2e210  least-privilege.json
SHA256

  RUN_ID="run-$(date -u +%Y%m%d-%H%M%S)"
  [[ "$RUN_ID" =~ ^[A-Za-z0-9-]+$ ]] || { echo "RUN_IDが不正です。英数字とhyphenだけを使います。" >&2; exit 2; }
  NAME="aip-c01-h3-$RUN_ID"
  SOURCE_SCRIPTS="$HOME/run_h3_cloudshell.sh"
  SOURCE_POLICY="$HOME/least-privilege.json"
  RUN_DIR="$HOME/$NAME"

  bash -n "$SOURCE_SCRIPTS"
  jq empty "$SOURCE_POLICY"
  if [[ -e "$RUN_DIR" || -L "$RUN_DIR" ]]; then echo "同名の保存先があります。削除せず停止します。" >&2; exit 1; fi
  EXISTING_GUARDRAILS="$(aws bedrock list-guardrails --region us-east-1 --output json --no-cli-pager | jq -c --arg name "$NAME" '[.guardrails[] | select(.name == $name) | {id, name}]')"
  if [[ "$EXISTING_GUARDRAILS" != "[]" ]]; then printf "同名Guardrailがあります。削除せず停止します: %s\n" "$EXISTING_GUARDRAILS" >&2; exit 1; fi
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

**照合で止まった場合**　`FAILED` や「通常のファイルではありません」と表示されたら、この実行ではまだAWSに問い合わせていません。確認を飛ばしてスクリプトを直接実行せず、資料の版・ファイル名・改行を確認します。自分が置いた未使用のファイルだけを別の場所に保管し、ホームの確認からやり直します。

サブシェル終了後は変数を参照できません。画面に表示された実行IDと実際のパスを控えてください。CloudShellの結果パスはPC上の`.h3-state`とは別です。スクリプトや雛形を編集せず実行します。

スクリプトは合成値でGuardrailを作成・version化し、`ApplyGuardrail`で出力を評価します。続いて作成したGuardrail ARNだけを許可するポリシーを`policy.json`として生成し、Policy Simulatorで対象ARNを`allowed`、別ARNを`implicitDeny`と評価します。Simulatorの結果はポリシー評価であり、実際のAPI権限を付与したりCloudShellの実効権限を変えたりしません。実際の操作は現在のセッション権限と組織の制約を受けます。

結果の保存先`$HOME/aip-c01-h3-$RUN_ID`で、次を確認します。

- `result.json`: fixture、Guardrails判定、匿名化後の出力、IAM評価
- `cleanup.json`: AWS resourceの残存リスト
- `policy.json`: 実行時に生成したポリシー

結果ファイルには識別情報が含まれる場合があります。内容を外部に共有しないでください。

## 期待する結果

`result.json`でfixtureが`synthetic-only`、`guardrail_action`が`GUARDRAIL_INTERVENED`、`masked_output`が`Contact {EMAIL}. Verification code: {SyntheticKey}.`、`allowed_resource`が`allowed`、`other_resource`が`implicitDeny`であることを確認します。通常終了時も`cleanup.json`の`remaining`が`[]`であることを確認し、失敗時と同じ完全一致名の一覧確認でも該当名が`[]`になることを確かめてください。どちらかが確認できなければ完了扱いにしません。

検査するのは`source=OUTPUT`の出力テキストです。ログ、ツール引数、検索文書まで自動で保護されたとは判断せず、各経路で保存・送信前に最小化、検証、伏せ字化を行います。

AWS実測のsanitized response: [ApplyGuardrail](evidence/aws-apply-guardrail-sanitized.json)、[IAM simulation](evidence/aws-iam-simulation-sanitized.json)。account、Guardrail ID、ARNのaccount/IDだけplaceholderに置き換え、判定、検出field、usage、coverageはresponseのまま保存しています。[抽出fieldとSHA-256](evidence/verification-summary.json)で照合できます。

## 失敗した場合

同じRUN_IDで再実行しないでください。端末に表示したRUN_ID、エラー、AWSアカウント、リージョン`us-east-1`を確認します。`result.json`と`cleanup.json`が両方ある場合は内容を読み、cleanupの残存を確認します。どちらかがない場合、Guardrailが作成された後に処理が止まった可能性があります。実行したCloudShellの同じアカウントとリージョンで、RUN_IDから作られる完全一致名を調べます。

```bash
(
  set -euo pipefail
  RUN_ID="ここに実行時のRUN_ID全体を貼り付ける"
  [[ "$RUN_ID" =~ ^run-[0-9]{8}-[0-9]{6}$ ]] || { echo "RUN_IDが空または形式違いです。実行時の値全体を貼り付けてください。" >&2; exit 2; }
  NAME="aip-c01-h3-${RUN_ID}"
  aws sts get-caller-identity
  aws bedrock list-guardrails --region us-east-1 --output json \
    | jq --arg name "$NAME" '[.guardrails[] | select(.name == $name) | {id, name}]'
)
```

一覧に一致するGuardrailがあれば、表示されたIDと名前がこの実行のものか確かめます。名前が完全一致しない、複数ある、実行アカウントを確認できない場合は削除や再実行を止めてください。自分の今回の実行と確認できた場合だけ、表示されたIDを使って詳細を確認します。`aws bedrock get-guardrail --guardrail-identifier "確認したID" --region us-east-1`で名前が完全一致することを見てから、`aws bedrock delete-guardrail --guardrail-identifier "同じID" --region us-east-1`を実行します。最後に一覧をもう一度確認して名前が消えたことを確かめます。一致するものが0件なら、そのアカウント・リージョンに対象が残っていないことを確認します。原因と片付けを確認してから、新しい一意なRUN_IDで再試行します。

- `AccessDeniedException`: 操作権限、SCP、permission boundary、session policyを確認します。権限を広げて回避しません。
- `ValidationException`: Guardrail ID/version、`source=OUTPUT`、content JSON、regexにlookaroundがないことを確認します。
- `ResourceNotFoundException`: 作成応答のGuardrail IDとリージョンを確認します。
- IAM評価が想定外: `Resource`が作成Guardrail ARNと完全一致するか確認します。
- `cleanup.json`の`remaining`に項目あり: RUN_IDから作られる名前とIDを照合し、同じ実行・アカウント・us-east-1の自分のGuardrailと確かめた場合だけ削除します。

削除後は同じアカウント・us-east-1の一覧に完全一致名がないことを確認します。ID・名前・所有者を確かめられない場合は削除せず、再実行もしません。

## 終了と片付け

### PCで今回の結果を片付ける

AWSを使った場合は、今回のGuardrailが残っていないことを先に確認します。PCの `sections/s04/h3` に戻り、今回の保存先だけを片付けます。

**削除する前に、メモの2行を順番に照合します。**

1. **作業場所**　PowerShellでは `(Get-Location).Path`、macOS / Linuxでは `pwd -P` を実行します。メモの1行目とパス全体が一致することを確認します。末尾が同じでも展開先が違えば、片付けずに[作業場所の確認](#作業場所を確かめる)に戻ります。
2. **保存先**　PowerShellでは `$H3State`、macOS / Linuxでは `printf '%s\n' "$H3_STATE"` を実行し、メモの2行目と照合します。作業場所の中のその保存先に、今回の `baseline.json` と `improved.json` が両方あることも確認します。

ターミナルを閉じて保存先が未設定なら、作業場所とメモにある保存先の2ファイルを照合できたときだけ、メモの2行目を設定し直します。例えば2行目が `.h3-state/trial2` の場合だけ、PowerShellでは `$H3State = '.h3-state/trial2'`、macOS / Linuxでは `H3_STATE=.h3-state/trial2` です。設定後は手順1から照合し直します。

**メモがない、値が一致しない、今回の結果か分からない場合は削除せずに止めます。** 2行とも一致し、今回の2ファイルを確認できたら、自分のOSの欄だけを実行します。

**Windows PowerShell**

```powershell
if ([string]::IsNullOrWhiteSpace($H3State)) {
    Write-Warning '保存先が未設定です。片付けは行いません。'
} else {
    .\.venv\Scripts\python.exe -m h3.scenario cleanup --state-dir "$H3State"
    Write-Output "終了コード $LASTEXITCODE"
}
```

**macOS / Linux**

```bash
if [ -n "${H3_STATE:-}" ]; then
    .venv/bin/python -m h3.scenario cleanup --state-dir "$H3_STATE"
    printf '終了コード %s\n' "$?"
else
    printf '%s\n' '保存先が未設定です。片付けは行いません。'
fi
```

**確認例**　今回の保存先が `.h3-state/trial2` なら、次のように表示されます。動画の `remaining` に加えて、手順書の版では保存先と削除したファイル名も表示します。

```text
{"remaining": [], "removed": ["baseline.json", "improved.json"], "state_dir": ".h3-state/trial2"}
終了コード 0
```

- **完了**　`state_dir` がメモの2行目と一致し、`removed` に2ファイルがそろい、`remaining` が `[]` で終了コードが0なら、今回の結果を片付けられました。初回に `.h3-state` を使った場合は、その名前が表示されます。今回が `trial2` なら、親の `.h3-state` と前回の結果は残します。親に対して続けて片付けを実行しないでください。
- **保存先が見つからない（終了コード2）**　`trial2` を `trial22` と入力した場合や、すでに片付けた場所を再指定した場合です。先ほどの実行結果とメモを照合します。別の場所を順に試すのは避けてください。
- **保存先が残った（終了コード1）**　`remaining` に残った保存先が表示されます。`removed` で削除済みの名前を確認します。変更したファイル、追加したメモ、リンクなどは残ります。中身を確かめずにフォルダごと削除しないでください。
- **削除した名前が一つだけ**　片方が実行前からなければ、終了コード0で `remaining` が空でも、今回2件とも片付けたとは確認できません。「未確認」と記録し、実習時に両方を同じ場所へ保存できたか見直します。

### CloudShellのファイルを整理する

出力先を控え損ねた場合は、ホーム直下から今回のRUN_IDに完全一致する結果フォルダだけを探します。特定できなければ削除しません。CloudShellでは結果パスの`cleanup.json`とGuardrails一覧を確認します。自分が今回アップロードした`run_h3_cloudshell.sh`と`least-privilege.json`、表示された一時作業フォルダ`WORK_DIR`、結果フォルダ`RUN_DIR`だけを片付けます。ホーム直下の同名ファイルが最初からあった場合や、所有者・内容・実行IDを確かめられない場合は削除しません。他者のファイルや用途不明の場所も残します。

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
