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

講義の資料リンクから [H2の配布リポジトリ](https://github.com/toma1110/aws-aip-c01-hands-on) を開き、「Code」からZIPをダウンロードします。ZIPを展開し、展開先の `sections/s03/h2` フォルダへ移動します。READMEと `requirements.txt` があることを確認してからターミナルを開きます。

各シナリオは `.h2-state` 内の合成チケットと監査記録を初期化します。新しく展開したフォルダで次を確認します。既存の環境やデータを使い回さないでください。自分のOSに合うコマンドだけを、1行ずつ実行してください。エラーが出たら次へ進まず、その内容を確認します。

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

Pythonは3.10以上、2つ目の結果は `[]` であることを確認します。名前が表示された場合はそこで止め、何も削除せず、ZIPを別の新しい場所に展開して同じ確認から始めます。

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS・Linux（bash、zsh）**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Ubuntuで `ensurepip is not available` と表示されることがあります。使っているPythonに対応するvenvパッケージ（例 `python3.12-venv`）が必要な場合があります。エラーが出たら表示内容を確認してください。途中まで作られた `.venv` は既存の作業と同じように保護し、その中で作成を繰り返さず、ZIPを別の新しい場所に展開してやり直します。そこで仮想環境を利用できるPython 3.10以上を使います。

有効化した後、まずPythonが新しいH2フォルダ内の仮想環境から起動していることを確認します。

```bash
python -c "import sys; print(sys.executable)"
```

パスに `.venv` が含まれていることを確認してから、同じターミナルで依存パッケージをインストールします。

```bash
python -m pip install -r requirements.txt
python -m pip check
```

依存関係の確認は、`No broken requirements found.` と表示されれば完了です。同じターミナルとフォルダのまま各シナリオ、テスト、後片付けを実行してください。

次の1行で、今回の保存先を確認します。表示されたパスを手元に控えてください。保存先はまだ作られません。

```bash
python -c "from pathlib import Path; print(Path('.h2-state').resolve())"
```

## 5つの出力を比べる

この演習は、承認なし、読み取り、承認、拒否、時間切れの順で確かめます。シナリオごとにチケットは初期状態へ戻ります。

| シナリオ | 出力で確かめること |
| --- | --- |
| `baseline` | 中断なしで曖昧な状態 `closed-ish` が書き込まれ、versionが2になる |
| `read` | 中断なしで読み取り、statusは `open`、versionは1のまま |
| `approve` | 書き込み前に中断し、承認後に再開してstatusが `investigating`、versionが2になる |
| `deny` | 書き込み前に中断し、拒否応答を処理するために再開する。statusは `open`、versionは1のまま |
| `timeout` | 書き込み前に中断するが再開しない。statusは `open`、versionは1のまま |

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

この例では、状態値が許可リストにあること、理由が必要な長さであること、チケットのversionが現在値と一致すること、request IDが所定の形式であることを確認します。承認は入力検証の代わりにはなりません。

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

次を検査します。

- 弱いbaselineで意図しない値が書き込まれる
- 書き込み前に処理が中断され、承認後だけ1回更新される
- 拒否と時間切れでは副作用がない
- 不正な状態値と古いversionは書き込み前に拒否される
- 同じ要求の再送では、最初の更新結果を返し、チケットを二重に更新しない
- 同じ要求IDで変更先、理由、または更新前に確認した版番号を変えた場合は、更新を拒否する
- cleanup後に生成状態が残らない

### 同じ要求をもう一度送るとどうなるか

テストでは、同じチケットを順番に更新します。最初の要求で調査中（`investigating`、版2）にし、別の要求で解決済み（`resolved`、版3）に進めます。その後、最初の要求をもう一度送ります。

| 操作 | 結果 | 現在のチケット |
| --- | --- | --- |
| 最初と同じ要求ID・同じ内容で再送 | 最初の結果（調査中、版2）を返す。`idempotent_replay` は `true` | 解決済み、版3のまま |
| 同じ要求IDで変更先などを変える | 同じ要求として扱えないため拒否 | 解決済み、版3のまま |
| 新しい要求IDで、古い版を指定する | 版が一致しないため拒否 | 解決済み、版3のまま |

要求ID（`request_id`）は、どの操作を再送したかを見分ける手掛かりです。チケットID、変更先、理由（前後の空白を除く）、更新前に確認した版番号（`expected_version`）も照合します。再送時に返るのはその要求の結果です。現在の状態はチケットを読み直して確認します。

この比較は自動テストの中で行います。5つのシナリオを順番に実行しても、毎回初期化するので版3には進みません。実習はローカルで1件ずつ処理します。同時に複数の更新が届く場合や、チケットと履歴の保存の途中で処理が止まった場合の一貫性は保証しません。

## 想定と異なる場合

1. `ModuleNotFoundError` なら、このREADMEのあるフォルダにいることと、準備で確認したPythonに依存パッケージをインストールできたことを確認します。
2. MCPサーバーが開始しない場合は、Pythonと`mcp`のversionを確認します。標準入出力サーバーはシナリオから起動します。
3. `H2_STATE_DIR is required`なら、`approval_demo.scenario`経由で実行しているか確認します。
4. 承認後も更新されない場合は、`ticket_id`、`status`、`reason`、`expected_version`、`request_id`の検証条件を確認します。
5. シナリオが終了しない場合は、この演習を実行したターミナルで Ctrl+C を押し、処理が止まってから後片付けに進みます。

Windowsでの確認時には、依存パッケージの `IncompleteFieldDefinitionWarning`（`lifespan`）や、MCPの `Processing request` というログが表示されました。これらが出ても、コマンドの終了コードが0で、JSONの状態や中断回数が説明どおりなら次へ進めます。エラーで止まった場合や結果が異なる場合は、先に上の項目を確認してください。

## 後片付け

シナリオやテストが終了したら、まず保存先をもう一度表示します。

```bash
python -c "from pathlib import Path; print(Path('.h2-state').resolve())"
```

**準備で控えたパスと一致したときだけ**、次の1行でチケットと監査記録を削除します。展開した場所が違えば、同じ `.h2-state` という名前でも別の保存先です。場所が違う、または分からないときは、ここで止めて実習に使ったフォルダを確認してください。

```bash
python -m approval_demo.scenario cleanup --state-dir .h2-state
```

第10章で見直せるように、保存先のメモに次の2点を追記します。

- `removed` に `tickets.json` と `audit.json` の両方があるか。
- `remaining` が `[]` になっているか。

エラーになった場合や、削除した2ファイルを確認できない場合は、実習時の場所と直前の記録を見直してください。片付け済みの場合もあるので、記録を作るためにシナリオを実行し直さないでください。`remaining` に名前が残っていたら、削除を進めず中身を確認します。

両方を確認できたら、次の1行目で空のフォルダだけを削除し、2行目で仮想環境の利用を終了します。

```bash
python -c "from pathlib import Path; Path('.h2-state').rmdir()"
deactivate
```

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
