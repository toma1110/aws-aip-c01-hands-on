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
- 最小権限として、MCPクライアントへ公開するツールを`get_ticket`と`update_ticket_status`に限定し、読み取りだけを承認不要の許可リストへ入れます。

本番用の承認画面、承認待ち状態の永続化、複数利用者の認証・認可、プロンプトインジェクション対策、大規模言語モデルのツール選択精度は対象外です。本番設計では、この演習の入力検証と承認だけで十分とは考えず、これらを別途設計・評価してください。

## 環境

- Python 3.10以上（Windowsでは3.10と3.13で動作を確認）
- Windows PowerShell、macOS、Linuxのいずれか
- 約200 MBの空き容量

この演習ではStrands Agents 1.51.0と、同じ環境で使えるMCP Python SDK 1.29.0を組み合わせます。`requirements.txt`に両方のバージョンを指定しています。

## 準備

教材を新しく展開し、このREADMEと `requirements.txt` があるフォルダでターミナルを開きます。各シナリオは `.h2-state` の `tickets.json` と `audit.json` を初期化します。別の演習や作業で使ったファイルを上書きしないよう、先に次の2つを確認してください。

```bash
python --version
python -c "import os; print([p for p in ('.venv', '.h2-state') if os.path.lexists(p)])"
```

Python 3.10以上で、2つ目の結果が `[]` なら準備を進めます。名前が表示された場合はここで止め、既存のフォルダには手を加えずに、教材を別の新しい場所に展開してください。macOSやLinuxで `python` コマンドがない場合は、仮想環境を作るまでの3つのコマンドで `python3` を使います。

```bash
python -m venv .venv
```

使っているターミナルに合わせて、次の一方だけを実行します。

**Windows PowerShell**

```powershell
.\.venv\Scripts\Activate.ps1
```

**macOS・Linux（bash、zsh）**

```bash
source .venv/bin/activate
```

以下は共通です。1行目の出力が今作った `.venv` の中のPythonを指すことを確かめてから、2行目を実行します。以降も同じターミナルとフォルダで進めてください。

```bash
python -c "import sys; print(sys.executable)"
python -m pip install -r requirements.txt
```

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

`deny`シナリオでは、まず `before_decision.stop_reason: interrupt` で書き込み前に判断待ちになったことを確認します。その後、プログラムが拒否応答 `no` をエージェントへ渡して処理を再開します。`after_decision` が出力され、`ticket.status: open` と `ticket.version: 1` が保たれていれば、拒否応答を処理した後に書き込みがなかったことを確認できます。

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
- request IDが同じ再試行は重複更新しない
- cleanup後に生成状態が残らない

## 想定と異なる場合

1. `ModuleNotFoundError` なら、このREADMEのあるフォルダにいることと、準備で確認したPythonに依存パッケージをインストールできたことを確認します。
2. MCPサーバーが開始しない場合は、Pythonと`mcp`のversionを確認します。標準入出力サーバーはシナリオから起動します。
3. `H2_STATE_DIR is required`なら、`approval_demo.scenario`経由で実行しているか確認します。
4. 承認後も更新されない場合は、`ticket_id`、`status`、`reason`、`expected_version`、`request_id`の検証条件を確認します。
5. シナリオが終了しない場合は、この演習を実行したターミナルで Ctrl+C を押し、処理が止まってから後片付けに進みます。

Windowsでの確認時には、依存パッケージの `IncompleteFieldDefinitionWarning`（`lifespan`）や、MCPの `Processing request` というログが表示されました。これらが出ても、コマンドの終了コードが0で、JSONの状態や中断回数が説明どおりなら次へ進めます。エラーで止まった場合や結果が異なる場合は、先に上の項目を確認してください。

## 後片付け

この演習を実行したフォルダで、チケットと監査記録を削除します。別の作業フォルダやデータを `--state-dir` に指定しないでください。

```bash
python -m approval_demo.scenario cleanup --state-dir .h2-state
```

`remaining: []` なら、状態ファイルは残っていません。名前が残っていたら、削除を進めず、そのファイルが何かを確認してください。次の1行目は空のフォルダだけを削除し、2行目は仮想環境の利用を終了します。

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
