# Strands AgentsとMCPで書き込み前の承認を確認する

## このハンズオンで解決する課題

架空のサポートチケットを使い、書き込みを判断が済むまで保留する仕組みを確かめます。読み取りはそのまま実行し、書き込みは許可された場合だけ進めます。この例では、`LocalToolModel`が生成AIモデルの代わりに決められたツールと引数を返すので、実際の人やAIモデルは判断しません。

- 読み取りは余計な承認なしで実行する
- 書き込みは実行直前で止まり、承認された場合だけ進む
- 拒否または時間切れではチケットを変更しない

> **実習での注意**　拒否と時間切れで共通するのは、チケットを更新しないことです。拒否では応答を処理するためにエージェントを再開します。再開しないのは時間切れのときだけです。

Strands Agentsは、モデルやツールを組み合わせてエージェントを作るSDKです。MCPはエージェントとツールをつなぐ共通の方式です。この例では、Strands AgentsのMCPクライアントが、PC上で動く小さなMCPサーバーからチケットの読み取り・更新ツールを利用します。

この演習は生成AIモデルを呼び出しません。`LocalToolModel`はStrands SDKのモデル用インターフェースに合わせた演習用実装で、指定済みのツール名と引数を返すだけです。文章を理解したり推論したりしないため、ここで試すのはモデルの判断力ではなく、Strands AgentsのHumanInTheLoopによる中断・再開と、設定済みの応答後に書き込みが進む流れです。

`baseline`、`read`、`approve`、`deny`、`timeout`は、受講者が承認画面で選ぶ対話操作ではありません。シナリオごとにチケットを`status: open`、`version: 1`へ戻し、プログラムが承認・拒否の応答を渡します。`timeout`は実時間を待たず、応答を返さずに処理を再開しないことで表します。データファイルは実行したディレクトリ内の`.h2-state`に作られます。各結果は独立しているため、順番に実行して比較できます。

## 安全境界と料金

- AWSアカウント、AWSリージョン、AWSリソース、サービスクォータは使いません。
- Amazon Bedrock AgentCoreも使いません。ローカルだけで承認境界を学べるためです。
- AWS料金は発生しません。必要なのはPythonパッケージを取得する通信だけです。
- 書き込み先は指定した一時ディレクトリ内の合成チケットだけです。本番データ、認証情報、個人情報を入力しないでください。
- MCPサーバーは読み取り用の`get_ticket`と、承認なしで曖昧な値を書き込む`baseline_update_ticket`、検証つきの`update_ticket_status`を提供します。baseline以外のシナリオでは、MCPクライアント側が利用するツールを読み取りと検証つき書き込みに絞り、`get_ticket`だけを承認不要に設定します。

本番用の承認画面、承認待ち状態の永続化、複数利用者の認証・認可、プロンプトインジェクション対策、大規模言語モデルのツール選択精度は対象外です。本番設計では、この演習の入力検証と承認だけで十分とは考えず、これらを別途設計・評価してください。

## 環境

- Python 3.10以上（Windowsでは3.10と3.13で動作を確認）
- Windows PowerShell、macOS、Linuxのいずれか
- 仮想環境とダウンロードしたパッケージの保存に、空き容量は約300 MBを目安にしてください。

この演習ではStrands Agents 1.51.0と、同じ環境で使えるMCP Python SDK 1.29.0を組み合わせます。`requirements.txt`に両方のバージョンを指定しています。

## 準備

初めて実行する方は、ここから進めてください。途中でターミナルを閉じた方は、[同じ実習を再開する](#同じ実習を再開する)に進みます。

[H2の配布リポジトリ](https://github.com/toma1110/aws-aip-c01-hands-on) の「Code」からZIPをダウンロードし、新しい場所に展開します。展開先の `sections/s03/h2` フォルダでターミナルを開きます。以降は自分のOSのコマンドだけを1行ずつ実行し、エラーが出たらそこで止めてください。

### ターミナルで作業場所を確認する

**Windows PowerShell**

```powershell
(Get-Location).Path
Get-ChildItem -Name
```

**macOS・Linux**

```bash
pwd
ls -1
```

次の2点を確認します。

- 最初のコマンドで表示されたパスが今回の展開先で、末尾が `sections/s03/h2`（Windowsでは `sections\s03\h2`）になっている。
- 一覧に `approval_demo` フォルダと `requirements.txt` がある。第28講のフォルダにも `requirements.txt` があるので、`approval_demo` まで確認します。

違う場所なら、そこで仮想環境を作らず、今回展開した `sections/s03/h2` でターミナルを開き直し、上の2行をもう一度実行します。

### Pythonと既存のファイルを確認する

各シナリオは `.h2-state` 内の合成チケットと監査記録を初期化します。実習用の仮想環境や以前の結果が残っていないか、先に確認します。

**Windows PowerShell**

```powershell
python --version
python -c "import os; print([p for p in ('.venv', '.h2-state') if os.path.lexists(p)])"
```

**macOS・Linux**

```bash
python3 --version
python3 -c "import os; print([p for p in ('.venv', '.h2-state') if os.path.lexists(p)])"
```

Pythonは3.10以上、2つ目の結果は `[]` であることを確認します。`[]` は、今いる場所に `.venv` も `.h2-state` もないという意味です。名前が表示された場合はそこで止め、何も削除せず、ZIPを別の新しい場所に展開して[作業場所の確認](#ターミナルで作業場所を確認する)から始めます。

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Activate.ps1 がスクリプトの実行制限で止まった場合は、設定を変えずに、[Windows PowerShellで仮想環境を直接使う](#windows-powershellで仮想環境を直接使う)に進みます。仮想環境の作成自体が失敗した場合は、そこで止めてエラーを確認します。

**macOS・Linux（bash、zsh）**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Ubuntuで `ensurepip is not available` と表示されることがあります。使っているPythonに対応するvenvパッケージ（例 `python3.12-venv`）が必要な場合があります。エラーが出たら表示内容を確認してください。途中まで作られた `.venv` は既存の作業と同じように保護し、その中で作成を繰り返さず、ZIPを別の新しい場所に展開してやり直します。そこで仮想環境を利用できるPython 3.10以上を使います。

有効化した後、まずPythonが新しいH2フォルダ内の仮想環境から起動していることを確認します。

```bash
python -X utf8 -c "import sys; print(sys.executable)"
```

表示された Python のフルパスを、再開用に控えます。今回展開した `sections/s03/h2` の中の `.venv` を指していることを確認してください。別の場所ならインストールに進まず、フォルダと仮想環境を確認します。

### パッケージをインストールする

同じターミナルで次の1行を実行します。

```bash
python -m pip install -r requirements.txt
```

### 準備ができたか確かめる

インストールが終わったら、次の2行を順に実行します。

```bash
python -c "from importlib.metadata import version; print(version('strands-agents'), version('mcp'), version('pytest'))"
python -m pip check
```

1行目で Strands Agents、MCP、pytest の順に `1.51.0 1.29.0 8.4.2`、2行目で `No broken requirements found.` と表示されることを確認します。`pip check` はインストール済みのパッケージ同士の依存関係を調べます。何も入れていない仮想環境でも同じメッセージが出るため、両方の結果を確認してください。

次の1行で、チケットと監査記録の保存先を確認します。初回はパスを控えます。このコマンドではフォルダは作られません。再開時にすでに控えがあれば、そのパスと一致するか確かめます。

```bash
python -X utf8 -c "from pathlib import Path; print(Path('.h2-state').resolve())"
```

初回はこのまま[5つの出力を比べる](#5つの出力を比べる)に進みます。再開時は下の注意を読んでから、続きの操作を選びます。

### Windows PowerShellで仮想環境を直接使う

`Activate.ps1` が実行制限で止まった場合は、設定を変えずに次のコマンドを使います。初回と再開で入口が異なります。再開で仮想環境を作り直さないでください。見出しを開き、該当する手順を選びます。

<details>
<summary>PowerShellで直接起動する手順を表示</summary>

#### 初回の確認

仮想環境の作成が正常に終わった場合だけ続けます。作成前の確認が `[]` でなかった、作成に失敗した、`Test-Path` が `False`、または表示されたフルパスが今回のH2フォルダ内の `.venv` を指していない場合は、そこで止めます。二つの表示が一致したらPythonのフルパスを再開用に控えます。

```powershell
Test-Path -LiteralPath '.\.venv\Scripts\python.exe'
(Resolve-Path -LiteralPath '.\.venv\Scripts\python.exe').Path
& .\.venv\Scripts\python.exe -X utf8 -c "import sys; print(sys.executable)"
```

#### 初回の依存パッケージ

```powershell
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
& .\.venv\Scripts\python.exe -c "from importlib.metadata import version; print(version('strands-agents'), version('mcp'), version('pytest'))"
& .\.venv\Scripts\python.exe -m pip check
& .\.venv\Scripts\python.exe -X utf8 -c "from pathlib import Path; print(Path('.h2-state').resolve())"
```

パッケージの版が `1.51.0 1.29.0 8.4.2`、依存関係が `No broken requirements found.` と表示されることを確認します。保存先を再開用に控えます。ここでエラーや別の結果が出たら、その先へ進みません。

#### 再開

以前控えた仮想環境のPythonのパスを照合します。`Test-Path` が `True` になり、実行ファイルの表示も控えと同じときだけ続けます。準備が途中で保存先の控えがない場合は、準備の保存先コマンドを実行して記録します。パッケージの導入途中なら「初回の依存パッケージ」へ戻り、版と依存関係を確かめます。保存先の控えがある場合は、同じパスと一致することを確認します。いずれかのパスが一致しない場合、または実習済みで保存先の控えがない場合はシナリオや片付けを実行しません。

```powershell
Test-Path -LiteralPath '.\.venv\Scripts\python.exe'
(Resolve-Path -LiteralPath '.\.venv\Scripts\python.exe').Path
& .\.venv\Scripts\python.exe -X utf8 -c "import sys; print(sys.executable)"
& .\.venv\Scripts\python.exe -X utf8 -c "from pathlib import Path; print(Path('.h2-state').resolve())"
```

#### シナリオとテスト

**片付けだけを再開する方は、シナリオとテストを実行せず、[片付け](#片付け)へ進みます。**

各コマンドを一つずつ実行し、[5つの出力を比べる](#5つの出力を比べる)の該当する表と照合してから次へ進みます。書き込みの有無をファイルでも確かめる場合は、先に[更新記録の見方](#書き込みの記録を確かめる任意)を読んでください。結果が違う、またはエラーが出た場合は止まり、片付けを実行しません。

```powershell
& .\.venv\Scripts\python.exe -m approval_demo.scenario baseline --state-dir .h2-state
```

```powershell
& .\.venv\Scripts\python.exe -m approval_demo.scenario read --state-dir .h2-state
```

```powershell
& .\.venv\Scripts\python.exe -m approval_demo.scenario approve --state-dir .h2-state
```

```powershell
& .\.venv\Scripts\python.exe -m approval_demo.scenario deny --state-dir .h2-state
```

```powershell
& .\.venv\Scripts\python.exe -m approval_demo.scenario timeout --state-dir .h2-state
```

```powershell
& .\.venv\Scripts\python.exe -m pytest -q
$LASTEXITCODE
```

テストの直後に終了コードを確認します。結果に `12 passed` と表示され、終了コードが `0` なら次へ進みます。テストは別の一時フォルダを使うので、実習の `.h2-state` にある2ファイルは残っています。

#### 片付け

先に保存先を表示し、開始時に控えたパスと一致することを確認します。違う、パスが分からない、または片付け済みか判断できない場合は止めます。

```powershell
& .\.venv\Scripts\python.exe -X utf8 -c "from pathlib import Path; print(Path('.h2-state').resolve())"
```

一致していたら一行ずつ実行します。

```powershell
& .\.venv\Scripts\python.exe -m approval_demo.scenario cleanup --state-dir .h2-state
```

保存先と一緒に、削除したファイル（`removed`）と残ったファイルなど（`remaining`）を記録します。`removed` に `tickets.json` と `audit.json` の両方があり、`remaining` が `[]` のときだけ続けます。それ以外はフォルダを残し、手動でファイルを削除しません。

```powershell
& .\.venv\Scripts\python.exe -c "from pathlib import Path; Path('.h2-state').rmdir()"
```

この手順では仮想環境を有効化していないので `deactivate` は実行しません。作業後はターミナルを閉じます。

</details>

## 同じ実習を再開する

前回作った `.venv` を使えるのは、作成が正常に終わり、Python のパスを控えてある場合です。作成途中で止まった場合や、どの環境か特定できない場合は、元のフォルダを残して ZIP を別の場所に展開し、[準備](#準備)から始めます。

1. 控えたパスの `.venv` の直前までが、前回使った `h2` フォルダです。そこでターミナルを開きます。Windows PowerShell で移動する例は `Set-Location -LiteralPath 'D:\学習 資料\aws-aip-c01-hands-on-main\sections\s03\h2'` です。引用符の中は自分の展開先に置き換えてください。
2. 前回この実習で作った仮想環境を使います。Windows PowerShellで通常どおり有効化できる場合は `.\.venv\Scripts\Activate.ps1` を実行します。スクリプト実行制限で止まる場合は、[PowerShellで直接起動する手順](#windows-powershellで仮想環境を直接使う)に進みます。macOS・Linuxは `source .venv/bin/activate` です。`venv` の作成は繰り返しません。
3. 通常の有効化では `python -X utf8 -c "import sys; print(sys.executable)"` の出力を、ドライブ名や親フォルダを含めて控えたパスと照合します。Windowsで直接Pythonを呼ぶ場合は、[PowerShellで直接起動する手順](#windows-powershellで仮想環境を直接使う)を確認します。別の場所を指していたら、インストールせずに手順1へ戻ります。
4. パッケージの導入前や途中で止めた場合は[パッケージのインストール](#パッケージをインストールする)から、インストール済みなら[準備の確認](#準備ができたか確かめる)から進めます。すでにシナリオを実行した方は、保存先 `.h2-state` のパスも照合します。控えがない場合や場所が違う場合は、シナリオも片付けも実行せずに止めてください。

**次のシナリオを実行すると、直前のチケットと監査記録は初期化されます。** 前回の結果を記録してから、続きのシナリオを選んでください。片付けだけが残っている場合は、シナリオを再実行せずに[後片付け](#後片付け)へ進みます。

## 5つの出力を比べる

この演習は、承認なし、読み取り、承認、拒否、時間切れの順で確かめます。シナリオごとにチケットは初期状態へ戻ります。

**初回は2つのファイルがなくても始められます。** 各シナリオの開始時に、プログラムが保存先の `tickets.json` と `audit.json` を確認します。両方ともなければ新しく作り、実習用の2ファイルがそろっていれば初期化します。

片方しかない場合や、実習用の記録と確認できない場合は、初期化する前に止まります。元のフォルダを残し、そこでの再実行や片付けはしないでください。通常の有効化を使った場合は `deactivate` を実行します。Windowsで直接Pythonを呼び出していた場合は、ターミナルを閉じます。ZIPを別の新しい場所に展開して[準備](#準備)からやり直します。

| シナリオ | 出力で確かめること |
| --- | --- |
| `baseline` | 中断なしで曖昧な状態 `closed-ish` が書き込まれ、versionが2になる |
| `read` | 中断なしで読み取り、statusは `open`、versionは1のまま |
| `approve` | 書き込み前に中断し、承認後に再開してstatusが `investigating`、versionが2になる |
| `deny` | 書き込み前に中断し、拒否応答を処理するために再開する。statusは `open`、versionは1のまま |
| `timeout` | 書き込み前に中断するが再開しない。statusは `open`、versionは1のまま |

### 書き込みの記録を確かめる（任意）

各シナリオを一つ実行し、画面の結果が表と合っていたら、**次のシナリオを始める前に**、準備で控えた `.h2-state` の `audit.json` をテキストエディタで開きます。内容を確認したら保存せずに閉じてください。次のシナリオで前の記録は初期化されます。

この実習の `audit.json` に残るのは、チケットに書き込んだときの記録です。`approve` と `deny` では、画面に `after_decision` が出たか、ファイルに何件の記録があるかをそれぞれ控えましょう。`timeout` でも同じ二つを確認し、違いを比べます。

<details>
<summary>5つのシナリオの更新記録と見比べる</summary>

| シナリオ | `audit.json` の内容 | 画面と照らして分かること |
| --- | --- | --- |
| `baseline` | 1件、`baseline-write` | 中断せずに `open` から `closed-ish` へ変更した |
| `read` | 0件、`[]` | チケットを読んだだけで、書き込んでいない |
| `approve` | 1件、`approved-write` | 承認後に再開し、`open` から `investigating` へ変更した |
| `deny` | 0件、`[]` | 拒否の応答を処理するために再開したが、書き込んでいない |
| `timeout` | 0件、`[]` | 再開せず、書き込んでいない |

記録がある場合は `event_type` が書き込みの種類です。変更前の `before_status` と変更後の `after_status` を見て、変更後の状態が画面の `ticket.status` と一致するか確かめます。

`deny` と `timeout` はどちらも `[]` です。再開の有無は画面の `after_decision` で見分けます。このファイルには、誰がいつ拒否したかは残りません。

</details>

`approve` の記録を開いている方は、[承認後に検証する5項目](#承認後に検証する5項目)も照合できます。

### チケットに指定できる状態

初期状態は `open` です。更新内容を検証する `update_ticket_status` で指定できる変更先は `investigating`（調査中）と `resolved`（解決済み）の二つです。設計例で `closed` を見た方も、この実習では解決済みに `resolved` を使います。

次の `baseline` だけは、検証を省いた別のツールを使います。そこで `closed-ish` が保存されるのは、入力を検証しなかったためです。シナリオに渡す値は設定済みなので、書き換える必要はありません。

## 1. 承認なしの書き込みを基準として見る

まず、承認制御のない書き込みがどうなるかを確認します。`agent.stop_reason: end_turn`と`agent.interrupt_count: 0`なら、処理が中断されずに終わっています。`ticket.status: closed-ish`、`ticket.version: 2`なら、曖昧な状態値が保存されたことを示します。この結果を次のシナリオと比べます。

```bash
python -m approval_demo.scenario baseline --state-dir .h2-state
```

## 2. 読み取りと承認後の書き込みを比べる

一般にHumanInTheLoopは、書き込みなどの処理を人の判断まで止める仕組みです。このデモでは画面上で人が選ぶのではなく、シナリオが事前に設定した応答をStrands Agentsへ渡します。ここではチケットを読む操作から始めます。`agent.interrupt_count: 0`は承認による中断がなかったこと、`ticket.status: open`と`ticket.version: 1`は読み取りで状態が変わっていないことを示します。

```bash
python -m approval_demo.scenario read --state-dir .h2-state
```

次に書き込みを試します。`approve`シナリオでは、プログラムが承認応答`yes`を渡します。JSONの`before_decision.stop_reason: interrupt`と`before_decision.interrupt_count: 1`で、書き込み前に一度中断したことを確認します。承認応答の後に処理が再開し、`after_decision`が出力されます。その後の`ticket.status: investigating`と`ticket.version: 2`は、設定済みの承認応答を受けて一度だけ更新されたことを示します。

```bash
python -m approval_demo.scenario approve --state-dir .h2-state
```

### 承認後に検証する5項目

人が承認しても、ツールは書き込む前に次の5項目を検証します。条件はこの実習で決めたものです。`approve` では値があらかじめ設定されているので、入力や編集は不要です。

| ツールに渡す項目 | `approve` の値 | 初めて送る要求で確かめること |
| --- | --- | --- |
| チケットID `ticket_id` | `TKT-1001` | `TKT-` の後に半角数字が4文字続き、チケットが存在する |
| 変更先 `status` | `investigating` | `investigating`（調査中）か `resolved`（解決済み）である |
| 更新理由 `reason` | `Synthetic alert confirmed by operator` | 前後の空白を除いて12文字以上ある |
| 更新前のバージョン `expected_version` | `1` | 1以上の整数で、更新直前のチケットのバージョンと一致する |
| 要求ID `request_id` | `REQ-ABC12345` | `REQ-` の後に半角英大文字（A〜Z）か半角数字（0〜9）が合計8文字続く |

例えば、更新理由が「調査対象の記録を確認中」（11文字）なら、前後に空白を足しても更新は止まります。「調査対象の記録を確認した」（12文字）は長さの条件を満たします。理由の内容が妥当かどうかは、承認する人が判断します。

**記録で確かめる場合**は、`approve` の直後、次の `deny` を始める前に `.h2-state/audit.json` を開きます。表の変更先は `after_status` に記録されます。残りの4項目は表と同じ名前です。`expected_version` が `1`、更新結果の `result` 内の `version` が `2` になっていることを確かめ、保存せずに閉じます。

## 3. 拒否と時間切れを確認する

`deny`シナリオでは、まず `before_decision.stop_reason: interrupt` で書き込み前に判断待ちになったことを確認します。その後、プログラムが拒否応答 `no` を処理するためにエージェントを再開します。`after_decision` が出力され、`ticket.status: open` と `ticket.version: 1` が保たれていれば、拒否応答を処理した後に書き込みがなかったことを確認できます。

```bash
python -m approval_demo.scenario deny --state-dir .h2-state
```

時間切れシナリオは応答を返さず、エージェントを再開しません。実時間は待ちません。出力に `decision: timeout-no-resume` があり、`after_decision` がなく、`ticket.status: open` と `ticket.version: 1` が保たれていれば、再開も書き込みもなかったことを確認できます。

```bash
python -m approval_demo.scenario timeout --state-dir .h2-state
```

## 4. 自動テストを実行する

```bash
python -m pytest -q
```

**別のコマンドを実行する前に**、PowerShellでは `$LASTEXITCODE`、macOS・Linuxでは `echo $?` でテストの終了コードを確認します。結果に `12 passed` と表示され、終了コードが `0` なら12件とも成功です。異なる場合は[想定と異なる場合](#想定と異なる場合)を確認します。

**テストに合格しても、実習のファイルは残ります。** テストは別の一時フォルダを使います。5つのシナリオで使った `.h2-state` の2ファイルは、この後の[後片付け](#後片付け)で保存先を照合してから削除します。

次を検査します。

- 弱いbaselineで意図しない値が書き込まれる
- 書き込み前に処理が中断され、承認後だけ1回更新される
- 拒否では再開し、時間切れでは再開しない。どちらもチケットは更新されない
- 5つのシナリオで、更新記録の件数と、書き込みがあった場合の種類・チケットID・変更前後の状態が想定どおりになる
- チケットIDの形式、変更先、更新前のバージョンのいずれかに誤りがあれば、チケットも更新記録も変わらない
- 更新理由が前後の空白を除いて11文字なら拒否され、12文字でほかの条件も満たすと更新される
- 要求IDの `REQ-` の後が7文字、9文字、または小文字を含む場合は、チケットも更新記録も変わらない
- 同じ要求の再送では、最初の更新結果を返し、チケットを二重に更新しない
- 同じ要求IDで変更先、理由、または更新前に確認したバージョンを変えた場合は、更新を拒否する
- `cleanup` は実習用の `tickets.json` と `audit.json` だけを削除し、ほかのファイルがあれば残して `remaining` にその名前を返す

### 承認後も更新を止めるのはどんなときか

調査中への変更を人が承認しても、確認した時点のバージョンが分からなければ、別の人がその後に更新したかを判断できません。そこで、読み取ったバージョンを `expected_version` に指定します。

例えば、バージョン1を確認したら、整数の `1` を渡します。この演習では1以上の整数だけを受け付けます。JSONの `true`（真偽値）、`"1"`（文字列）、`1.0`（小数）は、初回も再送時も拒否します。自動テストでは、MCPツールと保存処理の両方で、誤った指定ならチケットも監査記録も変わらないことを確かめます。

### 同じ要求をもう一度送るとどうなるか

テストでは、同じチケットを順番に更新します。最初の要求で調査中（`investigating`、バージョン2）にし、別の要求で解決済み（`resolved`、バージョン3）に進めます。その後、最初の要求をもう一度送ります。

| 操作 | 結果 | 現在のチケット |
| --- | --- | --- |
| 最初と同じ要求ID・同じ内容で再送 | 最初の結果（調査中、バージョン2）を返す。`idempotent_replay` は `true` | 解決済み、バージョン3のまま |
| 同じ要求IDで変更先などを変える | 同じ要求として扱えないため拒否 | 解決済み、バージョン3のまま |
| 新しい要求IDで、古いバージョンを指定する | バージョンが一致しないため拒否 | 解決済み、バージョン3のまま |

要求ID（`request_id`）は、どの操作を再送したかを見分ける手掛かりです。チケットID、変更先、理由（前後の空白を除く）、更新前に確認したバージョン（`expected_version`）も照合します。再送時に返るのはその要求の結果です。現在の状態はチケットを読み直して確認します。

この比較は自動テストの中で行います。5つのシナリオを順番に実行しても、毎回初期化するのでバージョン3には進みません。実習はローカルで1件ずつ処理します。同時に複数の更新が届く場合や、チケットと履歴の保存の途中で処理が止まった場合の一貫性は保証しません。

## 想定と異なる場合

1. `No module named 'approval_demo'` なら、今いるフォルダに `approval_demo` と `requirements.txt` があるか確認します。`No module named 'mcp'` や `PackageNotFoundError` なら、[再開手順](#同じ実習を再開する)で Python のパスが一致した場合だけ、[パッケージのインストール](#パッケージをインストールする)からやり直します。
2. MCPサーバーが開始しない場合は、Pythonと`mcp`のversionを確認します。標準入出力サーバーはシナリオから起動します。
3. `H2_STATE_DIR is required`なら、`approval_demo.scenario`経由で実行しているか確認します。
4. 承認後も更新されない場合は、[承認後に検証する5項目](#承認後に検証する5項目)と[更新前のバージョンの指定](#承認後も更新を止めるのはどんなときか)を確認します。新しい要求でバージョンが古い場合は、チケットを読み直し、今も同じ変更が必要かを判断してください。
5. シナリオが終了しない場合は、この演習を実行したターミナルで Ctrl+C を押し、処理が止まってから後片付けに進みます。
6. `この演習のチケットと監査記録を確認できません` など、保存内容を確認できないエラーが出た場合は、そこで止めます。`.h2-state/tickets.json` と `.h2-state/audit.json` を削除・編集せず、`reset`、`cleanup`、更新の再送も試しません。例えば、片付けでこのエラーが出たら2ファイルをそのまま残し、表示されたエラーと準備で控えた保存先を記録します。続けるときは教材を別の新しいフォルダへ展開し直し、その場所で「準備」から始めます。元のフォルダはそのまま残してください。

Windowsでの確認時には、依存パッケージの `IncompleteFieldDefinitionWarning`（`lifespan`）や、MCPの `Processing request` というログが表示されました。これらが出ても、コマンドの終了コードが0で、JSONの状態や中断回数が説明どおりなら次へ進めます。エラーで止まった場合や結果が異なる場合は、先に上の項目を確認してください。

## 後片付け

シナリオやテストが終了したら、まず保存先をもう一度表示します。

```bash
python -X utf8 -c "from pathlib import Path; print(Path('.h2-state').resolve())"
```

**準備で控えたパスと一致したときだけ**、次の1行でチケットと監査記録を削除します。展開した場所が違えば、同じ `.h2-state` という名前でも別の保存先です。場所が違う、または分からないときは、ここで止めて実習に使ったフォルダを確認してください。

```bash
python -m approval_demo.scenario cleanup --state-dir .h2-state
```

第10章で見直せるように、保存先のメモに次の2点を追記します。

- `removed` に `tickets.json` と `audit.json` の両方があるか。
- `remaining` が `[]` になっているか。

エラーになった場合や、削除した2ファイルを確認できない場合は、実習時の場所と直前の記録を見直してください。片付け済みの場合もあるので、記録を作るためにシナリオを実行し直さないでください。`remaining` に名前が残る場合は、その名前を保存先と一緒に控えます。演習が片付けるのは上の2ファイルだけです。ほかのファイルは消さず、フォルダを残します。通常の有効化を使った場合は `deactivate` で終了し、Windowsで直接Pythonを呼び出していた場合はターミナルを閉じます。

両方を確認できたら、次の1行目で空のフォルダだけを削除します。通常の有効化を使った場合だけ2行目を実行し、Windowsで直接Pythonを呼び出していた場合はターミナルを閉じます。

```bash
python -c "from pathlib import Path; Path('.h2-state').rmdir()"
deactivate
```

1行目でフォルダが空ではないと表示されたら、手動で削除せず、フォルダを残します。通常の有効化を使った場合は `deactivate` で終了し、Windowsで直接Pythonを呼び出していた場合はターミナルを閉じます。

仮想環境は残ります。不要であれば、今回新しく作った演習フォルダの中にあることを確認してから、ファイル管理画面で `.venv` だけをごみ箱に移します。AWS側で削除するものはありません。

## 実務へ持ち帰る判断

- 手順が固定できるなら、モデルに選択させず決定的なワークフローを優先する
- ツールの入力仕様、許可値、楽観的ロック、冪等性を先に実装する
- 読み取りまで一律承認にせず、副作用とリスクに応じて承認を置く
- 拒否、時間切れ、再試行、監査記録を正常系と同じ重要度で設計する
- MCPは接続方法をそろえるものであり、接続先の権限や安全性を自動的に保証するものではない

## 参照した一次情報

- Strands Agents Python SDK: https://github.com/strands-agents/sdk-python
- Strands Agents Human in the Loop: https://strandsagents.com/docs/user-guide/concepts/agents/interventions/human-in-the-loop/
- Strands Agents MCP client API: https://strandsagents.com/docs/api/python/strands.tools.mcp.mcp_client/
- MCP Python SDK: https://github.com/modelcontextprotocol/python-sdk
