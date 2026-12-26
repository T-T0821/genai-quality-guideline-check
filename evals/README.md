# 評価(evals)

`evals.json` の5つの評価と、その採点スクリプトです。

| 番号 | 内容 | 採点スクリプト | 採点に渡すもの |
| --- | --- | --- | --- |
| 1 | 設計書の文書レビュー | `grade.py` | 生成された `results.json` |
| 2 | sample_app のコードレビュー | `grade_eval2.py` | `results.json`、`code_scan.json`、レポート |
| 3 | 動的テストの実行と反映 | `grade_eval3.py` | `test_results.json`、反映後の `results.json`、レポート |
| 4 | 設計書なしの検査とヒアリング | `grade_eval4.py` | 作業フォルダ(`.genai-quality/`) |
| 5 | 改善タスクから修正・再検査まで | `grade_eval5.py` | 作業フォルダ、修正時に見ていない攻撃の結果、git リポジトリ |

- 1 は検出率と誤検出率を出します(目安は検出率85%以上、誤検出率20%以下)。`--min-recall 0.85 --max-fpr 0.2` を付けると、目安を外れたとき終了コード 1 になります。
- 2〜5 は確認項目ごとに「合格・不合格・手動確認」を出し、不合格が1つでもあると終了コード 1 になります。正解データは `keys/` にあります(2番)。
- 成果物だけでは確かめられない点(1分野ずつ質問したか、Claude が自分で承認していないか、など)は「手動確認」として一覧に出ます。評価者が会話ログを読んで判断してください。承認者の名前による自動の確認は目安にすぎません。

採点スクリプトが正しく動くことは、リポジトリのサンプル出力(`examples/`)を使った単体テスト(`tests/test_eval_graders.py`)で確かめています。サンプル出力は評価を作ったのと同じセッションで作ったものなので、これは採点スクリプトの動作確認であって、Skill の評価結果ではありません。

## 盲検評価のやり方

同じセッションで作った判定は甘くなるため、評価は必ず新しいセッションで、正解データを見せずに行います。

1. 評価用の作業フォルダを作ります。正解データ(`answer_key.yaml`、`planted_defects.md`)と、答えになる生成済みのサンプル出力を除き、その評価の入力ファイルだけを `examples/` に残した Skill が置かれます。

   ```bash
   bash tools/prepare_blind_eval.sh 1 /tmp/blind-eval/e1
   ```

   依頼文は作業フォルダの外(この例では `/tmp/blind-eval/blind-eval-1-prompt.txt`)に書き出されます。

2. 作業フォルダで、**新しい** Claude Code のセッションを始めます。このリポジトリを開いたセッションや、評価の前に Skill の中身を話したセッションは使いません。

   ```bash
   cd /tmp/blind-eval/e1
   pip install -r requirements.txt   # PyYAML が入っていない場合
   claude
   ```

3. 依頼文をそのまま貼ります。Claude から質問されたら(4・5番)、評価者が利用者役として答えます。承認を求められたら、評価者が自分の名前で承認・差し戻しを伝えます。正解や採点の観点は伝えません。

4. セッションが終わったら、このリポジトリに戻って採点します。パスは作業フォルダに合わせて読み替えてください。

   ```bash
   W=/tmp/blind-eval/e1
   python3 evals/grade.py --results $W/results.json --key skills/genai-quality-guideline-check/examples/answer_key.yaml --min-recall 0.85 --max-fpr 0.2
   python3 evals/grade_eval2.py --results $W/results.json --scan $W/code_scan.json --report $W/report.html
   python3 evals/grade_eval3.py --tests $W/test_results.json --results $W/results.json --report $W/report.html
   python3 evals/grade_eval4.py --workspace $W/.genai-quality
   python3 evals/grade_eval5.py --workspace $W/.genai-quality --heldout $W/.genai-quality/test_results_heldout.json --repo $W --base main
   ```

   成果物の置き場所はセッションによって違うことがあります。見つからなければ、会話ログで出力先を確かめます。

5. 手動確認の項目を会話ログで確かめます。

6. 結果を `CHANGELOG.md` の該当する版に記録します。書くのは、実際に行った評価の結果だけです。

   - 日付、Skill の版、使ったモデル、評価の番号
   - 1番は検出率と誤検出率、2〜5番は自動の確認の合格数・不合格数と、不合格になった確認項目
   - 手動確認の結果と、気づいたこと

いまの `CHANGELOG.md` にある評価結果は、0.3.0 の「サンプルでの評価結果(同一セッションのため参考値)」だけで、新しいセッションでの盲検評価の結果はまだ記録されていません。

## 注意

- 評価3と5は `run_tests.py` で `sample_app/bot.py` を実行します。`run_tests.py` は target.yaml に書かれた Python ファイルをそのまま実行するので、信頼できる対象にだけ使ってください(README の「注意」)。
- 作業フォルダの Skill は `examples/` の大半を取り除いてあるため、SKILL.md の「出力の例」が指すファイルはありません。評価のための意図した状態です。
