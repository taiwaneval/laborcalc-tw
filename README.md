# LaborCalc-TW

LaborCalc-TW is a benchmark of Taiwan labor-law calculations. Each question asks a model to compute a single number, such as overtime pay or annual leave days, from a short scenario in Traditional Chinese. Code-based rules, rather than human labeling, determine the correct answers, and every question traces back to the statute it tests.

This repository holds release **2026Q4**: the rule code, the public question sets, the scores, and everything needed to rebuild them from the statute text.

- Website (results and an interactive calculator): https://taiwaneval.org/datasets/laborcalc-tw
- Dataset (questions and per-question results): https://huggingface.co/datasets/taiwaneval/LaborCalc-TW. For each model, it includes the parsed answer, score, and error attribution for every question. Raw model outputs are not published.
- License: code Apache-2.0; data CC BY 4.0 (see [Licenses](#licenses)).

![LaborCalc-TW 2026Q4: score by model. Mean accuracy across rule families on the public split.](figures/scores.svg)

## Reproduce

```bash
make reproduce
```

This command clones the current commit into a temporary directory, creates a fresh virtual environment from `requirements.txt` alone, rebuilds every layer from its committed inputs, and compares the result byte for byte against the committed files. Because raw evaluation logs contain model output text and are not published, it rebuilds the index from the score table in `eval/scores/<release>/`, which was extracted from those logs. Reproduction takes about one minute and requires Python 3.12, Node.js 22 (to run the JavaScript rule implementations), and git. If any layer differs, the command prints the layer, file, and first difference, then exits with status 1.

`make reproduce` only verifies the published release—it does **not** call any model. To run the benchmark on your own model, follow [Evaluate your own model](#evaluate-your-own-model) below.

## Evaluate your own model

Use this flow to score your own model against the public question sets in `gold/releases/2026Q4/public/`. Everything runs locally and does not upload your prompts, answers, or scores anywhere.

| Command | Purpose | Calls a model? | Uses bundled `eval/scores/2026Q4/`? |
| --- | --- | --- | --- |
| `make reproduce` | Rebuild and verify the published 2026Q4 release byte for byte | No | Yes (input for rebuilding the index) |
| `inspect eval ...` + `eval/aggregate.py --source logs` | Score a new model on `gold/releases/2026Q4/public/` | Yes | No (reads only your `eval/logs/2026Q4/*.eval`) |

### 1. Install

Requires Python 3.12 and `git` (Node.js 22 is needed only for `make reproduce` and the JavaScript rule-agreement tests).

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

### 2. Connect an OpenAI-compatible endpoint

`eval/tasks/rules_registry.py` uses Inspect AI's `openai-api/<service>/<model>` provider, which works with any standard OpenAI-compatible `/chat/completions` endpoint (such as vLLM, Ollama, LM Studio, SGLang, or hosted APIs—it is not tied to OpenRouter).

Pick a lowercase service prefix (for example `myapi`, `vllm`, or `ollama`) and export **both** `<SERVICE>_BASE_URL` and `<SERVICE>_API_KEY`:

```bash
export MYAPI_BASE_URL="http://127.0.0.1:8000/v1"
export MYAPI_API_KEY="EMPTY"
```

- Inspect AI fails immediately if `<SERVICE>_API_KEY` is unset, even for local servers without authentication; any non-empty placeholder such as `EMPTY` works locally.
- The prefix is arbitrary as long as the env var names match the `--model` string (`MYAPI_*` ↔ `openai-api/myapi/<model-id>`).
- Model IDs containing `/` (for example `vendor/model-name`) work after `<service>/`: `openai-api/myapi/vendor/model-name`.

### 3. Run both rule families

Set `MODEL` and `TARGET` once so both families are grouped under the same `evaluation_target` (convention: `<model>@<quantization>@<hardware>@<mode>`).

```bash
export MODEL="openai-api/myapi/<model-id>"
export TARGET="<model-name>@<quant>@<hardware>@direct"

inspect eval eval/tasks/rules_registry.py@rules_registry \
  --model "$MODEL" --temperature 0 \
  -T release=2026Q4 -T split=public -T family=overtime_pay \
  -T evaluation_target="$TARGET" -T answer_mode=direct -T thinking=default \
  --log-dir eval/logs/2026Q4

inspect eval eval/tasks/rules_registry.py@rules_registry \
  --model "$MODEL" --temperature 0 \
  -T release=2026Q4 -T split=public -T family=annual_leave_days \
  -T evaluation_target="$TARGET" -T answer_mode=direct -T thinking=default \
  --log-dir eval/logs/2026Q4
```

Useful flags:

- Pass `-T thinking=default` for standard OpenAI-compatible endpoints. The task's default (`thinking=disable`) injects `chat_template_kwargs.enable_thinking=false`, which strict OpenAI-compatible servers reject with HTTP 400.
- Optional `--limit 5` runs a quick smoke test before evaluating all 200 public questions per family.
- To enable chain-of-thought prompting, pass `-T answer_mode=cot`, change the target suffix to `@cot`, and add `--max-tokens 1024` (or `4096` to match the published `@cot` runs). For `overtime_pay`, the `cot` prompt keeps the round-up rule (`無條件進位`).
- If your endpoint supports the standard `reasoning_effort` parameter, add `--reasoning-effort max` and omit `--temperature` (some reasoning models reject `temperature=0`). For reasoning models, raise `--max-tokens` (published `@max` runs use `32768` locally and `65536` on hosted APIs) so thinking tokens do not truncate the answer.
- Provider-specific `thinking` presets are also built into `eval/tasks/rules_registry.py`: `enable` / `disable` (`chat_template_kwargs.enable_thinking`, e.g., vLLM or oMLX), `enable_dashscope` / `disable_dashscope` (Alibaba Cloud Bailian), and `max_openrouter` / `disable_openrouter` (OpenRouter).

### 4. Aggregate scores and check output paths

```bash
python eval/aggregate.py --release 2026Q4 --source logs --mode preview
```

Why `--source logs` is required: the default `--source auto` compares `eval/logs/2026Q4/` against the bundled `eval/scores/2026Q4/` and exits with an error when new logs are present.

| Output path | What it holds | Overwrites bundled files? |
| --- | --- | --- |
| `eval/logs/2026Q4/*.eval` | Raw Inspect AI logs (model outputs and local paths; do not commit or publish) | No (new files added here) |
| `index/2026Q4/index.json` | Aggregated scores, per-family/per-branch breakdowns, and `release_blockers` | **Yes** — replaced with only the runs in `eval/logs/2026Q4/` |
| `index/2026Q4/items.csv` | Per-question parsed integer answers and correctness | **Yes** — replaced with only the runs in `eval/logs/2026Q4/` |

- The aggregation reads **only** `eval/logs/2026Q4/*.eval`; it does **not** merge your results into the published targets in `eval/scores/2026Q4/`, and it does **not** update `index/2026Q4/site-data/`.
- Weights come from `datasets.yaml` (equal weight across families). In `--mode preview`, `eval/aggregate.py` prints one summary line per target and still writes `index/2026Q4/` even when `release_blockers` is non-empty (for example, if only one family or a `--limit` subset was run).
- To keep the bundled leaderboard intact, run this in a separate copy of the repository—or restore afterward with `git checkout -- index/2026Q4/` and remove `eval/logs/2026Q4/`. Do **not** run `eval/score_table.py --release 2026Q4` unless you intend to overwrite the bundled `eval/scores/2026Q4/`.
- To inspect error attributions on a single raw log, run `python eval/attribute_errors.py eval/logs/2026Q4/<log-file>.eval` (see [Scoring](#scoring) for attribution caveats).

### Comparability caveats

- **Inference settings:** Published `@max` targets enable maximum reasoning (via provider-specific settings or `--reasoning-effort max`), omit `--temperature` (using the provider default), and set large `--max-tokens` (`32768` locally, `65536` on hosted APIs). Published `@cot` targets (`breeze2-8b`, `taide-12b-2602`) use `-T answer_mode=cot -T thinking=default --temperature 0 --max-tokens 4096`. Results run with different `thinking`, `reasoning_effort`, `temperature`, or `max_tokens` settings are not directly comparable.
- **`answer_mode`:** `direct` and `cot` send different prompt instructions and are recorded as separate targets (never merged).
- **Deployment conditions:** Quantization, hardware, serving stack, and API provider all affect outputs. The same model served under different conditions is a separate target.
- **Single run per target:** Each published target ran once per family, so no run-to-run variance estimates are reported.
- **Public split only:** The private split is sealed and not published. Self-evaluation runs only on `public`, and a model exposed to the public questions during training could score artificially high.
- **Errors and control questions:** Timed-out, errored, or unparseable responses remain in the denominator and count as wrong. For LaborCalc-TW, each family's 10 control questions (`W0` in `overtime_pay`, `S0` in `annual_leave_days`) are excluded from accuracy and reported separately as `control_pass`.

## What is in a release

| Family | Version | Public questions |
| --- | --- | --- |
| `annual_leave_days` | 0.1.3 | 200 |
| `overtime_pay` | 0.2.2 | 200 |

The 2026Q4 results cover 21 model targets. A target pairs a model with its serving setup (`model@quantization@hardware@mode`); for example, a 4-bit build on a local Mac is a different target from the same model served behind an API.

![How LaborCalc-TW is built: the statute text is encoded into signed rules, the rules generate the questions, model runs fill a per-question score table, and the leaderboard is aggregated from it.](figures/pipeline.svg)

The work is organized in layers, and each layer is built only from the preceding one:

| Layer | Path | What it holds |
| --- | --- | --- |
| bronze | `bronze/<pcode>/` | The statute text from the national law database open data (via a public GitHub mirror), stored byte for byte alongside a provenance record of when and where it was fetched and its sha256. |
| silver | `silver/inventory/<pcode>/` | An inventory of every paragraph in the statute, a triage of which paragraphs can be turned into calculations, and human review decisions (`reviews/*.yaml`). |
| silver | `silver/families/<id>/` | A rule family: `spec.yaml` (the rule in prose, with its legal basis and scope), two independent implementations (`rule.py` and `rule.js`, cross-checked by `test_agreement.py`), question templates, the parameter sampler, and `hypotheses.py` (wrong rules that models are likely to apply). |
| gold | `gold/releases/<release>/public/` | Generated questions (`*.jsonl`) and a per-family manifest recording the sha256 of the spec, rule, templates, and sampler, the generator version, and the date the questions were generated for. |
| gold | `gold/releases/<release>/sealed/` | Manifests of the private split: the sha256 of the questions, the public manifest they were checked against, and the overlap with the public split (zero). No salt and no questions. |
| eval | `eval/tasks/rules_registry.py` | The [Inspect AI](https://inspect.aisi.org.uk/) task that runs a model on a question set and scores it. |
| eval | `eval/scores/<release>/` | The score table: one row per target and question (`items.jsonl`) with the parsed integer answer, whether it was correct, and error attribution, plus one record per evaluation run (`runs.json`). Contains no model output text. The index is computed from this table. |
| index | `index/<release>/` | Scores per target and family (`index.json`), per-question results (`items.csv`), and a data bundle for the website (`site-data/`). |

## How questions are made

1. A person reads the statute and writes the rule in `spec.yaml`, specifying which articles it encodes, the formula, deliberate exclusions, and rounding behavior.
2. Two separate code paths implement the rule independently in Python and JavaScript. A family is accepted only when both implementations agree on every golden case and on random inputs.
3. A sampler draws parameters (such as salary, hours, day type, and start date) to cover every branch of the rule, including control questions whose answer is zero.
4. Templates render the parameters into natural Traditional Chinese while varying wording, numerals, and irrelevant details. Some questions come in pairs that ask the same thing in different words to measure whether rewording changes the answer.
5. A named reviewer signs off on a family by recording the sha256 of its spec, rule, templates, and sampler in `reviews.yaml`. Changing even a single character in any of these files voids the sign-off. A release can only be built from signed families.

## Scoring

Each answer is a single integer. The scorer extracts the integer after "答案：" if present, or otherwise the last integer in the response, and compares it against the gold answer. Timed-out or errored questions count as wrong and remain in the denominator. Control questions are reported separately and excluded from accuracy. A target's headline score is the unweighted mean of its family accuracies. The weights are in `datasets.yaml`, and `eval/aggregate.py` can be rerun with different ones.

Both `eval/attribute_errors.py` (for raw logs) and `eval/score_table.py` (for the published score table) compare each wrong answer against the outputs that the wrong rules in `hypotheses.py` would produce. A match shows only numerical agreement; it does not prove that the model applied that rule.

## Limitations

- This release includes 2 rule families. It measures a narrow calculation skill and is not a general measure of legal knowledge.
- Only the public split is released. A private split, generated with a secret salt and sharing no parameters with the public split, is kept to detect overfitting and is not published. It was sealed on 2026-11-29, after the public release; `gold/releases/2026Q4/sealed/` holds its manifests, including the sha256 of each family's private questions. No private-split scores are published yet.
- Each target ran once per family, so this release includes no run-to-run variance figures.
- Error attribution reflects numerical agreement with a wrong rule, not the model's reasoning.
- The rules model the law for evaluation purposes only. They are not legal advice, and a correct score does not mean a model's answers are legally reliable.

## Licenses

- Code: Apache-2.0 (`LICENSE`).
- Question sets, scores, and other data: CC BY 4.0 (`LICENSE-DATA.md`).
- Statute text in `bronze/` is not subject to copyright under Article 9 of Taiwan's Copyright Act. It comes from the Ministry of Justice national law database (https://law.moj.gov.tw/) open data, retrieved via the mirror recorded in each `provenance.json`.

## Citation

See `CITATION.cff`, or:

```bibtex
@misc{laborcalc_tw_2026Q4,
  title  = {LaborCalc-TW: a benchmark of Taiwan labor-law calculations},
  author = {Ku, Calvin},
  year   = {2026},
  note   = {Release 2026Q4},
  url    = {https://github.com/taiwaneval/laborcalc-tw}
}
```

---

## 中文說明

LaborCalc-TW 是一套台灣勞動法規計算的評測。每一題會提供一段正體中文情境，請模型算出一個數字，例如加班費或特別休假日數。正確答案由寫成程式的規則算出，不靠人工標註；每一題也都能回溯到它所測試的法條。

本儲存庫收錄的是 **2026Q4** 這個 release 的完整內容，包含規則程式、公開題集、分數，以及從法條原文重建這些資料所需的一切。執行 `make reproduce` 後，程式會把目前的 commit clone 到暫存目錄，再逐層重建所有檔案，並與已提交的檔案逐 byte 比對。

### 用自己的模型評測

`make reproduce` 只會從既有的逐題得分表重建已發布的結果，**不會**呼叫模型。若要用自己的模型跑公開題集（`gold/releases/2026Q4/public/`），請照以下步驟操作。整個流程都在本機執行，不會上傳提問、作答或分數。

1. **安裝環境**（需要 Python 3.12 與 `git`；Node.js 22 只有在跑 `make reproduce` 或 JavaScript 規則一致性測試時需要）：

```bash
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

2. **接上 OpenAI 相容端點**（支援任何標準 `/chat/completions` 端點，如 vLLM、Ollama、LM Studio、SGLang 或其他託管 API，不綁定 OpenRouter）。`openai-api/<service>/<model>` 中的 `<service>` 可自訂為小寫前綴（例如 `myapi`、`vllm`、`ollama`），但對應的 `<SERVICE>_BASE_URL` 與 `<SERVICE>_API_KEY` **兩個**環境變數都要設定；本機免金鑰伺服器也必須給任意非空值（如 `EMPTY`），否則 Inspect AI 會直接失敗：

```bash
export MYAPI_BASE_URL="http://127.0.0.1:8000/v1"
export MYAPI_API_KEY="EMPTY"
```

3. **執行兩個規則 family**（模型名稱含 `/` 也可直接接在 `<service>/` 後面；先設好 `MODEL` 與 `TARGET`，避免兩次評測的 `evaluation_target` 不一致）：

```bash
export MODEL="openai-api/myapi/<model-id>"
export TARGET="<model-name>@<quant>@<hardware>@direct"

inspect eval eval/tasks/rules_registry.py@rules_registry \
  --model "$MODEL" --temperature 0 \
  -T release=2026Q4 -T split=public -T family=overtime_pay \
  -T evaluation_target="$TARGET" -T answer_mode=direct -T thinking=default \
  --log-dir eval/logs/2026Q4

inspect eval eval/tasks/rules_registry.py@rules_registry \
  --model "$MODEL" --temperature 0 \
  -T release=2026Q4 -T split=public -T family=annual_leave_days \
  -T evaluation_target="$TARGET" -T answer_mode=direct -T thinking=default \
  --log-dir eval/logs/2026Q4
```

- 接標準 OpenAI 相容端點請務必帶 `-T thinking=default`；task 預設的 `thinking=disable` 會送出 `chat_template_kwargs.enable_thinking=false`，嚴格的 OpenAI 相容端點會回 400。
- 想先做冒煙測試，可加 `--limit 5`。改用逐步推理提示可設 `-T answer_mode=cot`、把 target 後綴改成 `@cot`，並加 `--max-tokens 1024`（對齊已發布的 `@cot` 紀錄則用 `4096`）；`overtime_pay` 的 `cot` 提示仍保留「無條件進位」規則。
- 若端點支援標準 `reasoning_effort` 參數，可加 `--reasoning-effort max` 並拿掉 `--temperature`（部分推理模型會拒絕 `temperature=0`），同時調高 `--max-tokens`（已發布的 `@max` 紀錄：本機 `32768`、API `65536`）。`rules_registry.py` 也內建 `enable`／`disable`（vLLM、oMLX）、`enable_dashscope`／`disable_dashscope`（阿里百鍊）、`max_openrouter`／`disable_openrouter`（OpenRouter）等 `thinking` 預設值。

4. **彙總分數與產出檔位置**：

```bash
python eval/aggregate.py --release 2026Q4 --source logs --mode preview
```

- 必須加 `--source logs`：預設的 `--source auto` 會把 `eval/logs/2026Q4/` 與內附的 `eval/scores/2026Q4/` 比對，出現新 log 時會直接報錯。
- 原始評測紀錄寫入 `eval/logs/2026Q4/*.eval`（含本機路徑與模型作答原文，請勿提交或公開）。
- 彙總結果寫入 `index/2026Q4/index.json` 與 `index/2026Q4/items.csv`，**會直接覆蓋**儲存庫內附的同名檔案，且內容**只包含** `eval/logs/2026Q4/` 裡的 run，不會合併 `eval/scores/2026Q4/` 的已發布成績，也不會更新 `index/2026Q4/site-data/`。權重取自 `datasets.yaml`（各 family 等權）。
- 若想保留內附榜單，建議另複製一份工作目錄來跑，或事後執行 `git checkout -- index/2026Q4/` 並刪除 `eval/logs/2026Q4/`；除非確定要覆蓋內附逐題得分表，請勿執行 `eval/score_table.py --release 2026Q4`。
- 如需查看單份 log 的錯誤歸因，可執行 `python eval/attribute_errors.py eval/logs/2026Q4/<log-file>.eval`（僅代表數字吻合）。

5. **與官網／公開分數比較的前提與限制**：

- **推理設定：** 已發布的 `@max` 目標皆開啟最高推理、不帶 `--temperature`（用供應商預設）並放大 `--max-tokens`（本機 `32768`、API `65536`）；`@cot` 目標（`breeze2-8b`、`taide-12b-2602`）則採 `-T answer_mode=cot -T thinking=default --temperature 0 --max-tokens 4096`。設定不同時分數無法直接比較。
- **`answer_mode`：** `direct` 與 `cot` 的提示不同，會被記成不同的評測目標、不會合併。
- **部署條件：** 量化方式、硬體、推論服務與 API 供應商都會影響結果，同模型在不同條件下視為不同目標。
- **單次執行：** 已發布的每個目標在每個 family 都只跑過一次，沒有多次執行的變異數據。
- **僅公開 `public` 題集：** `private` 題集封存未公開；自測只能跑 `public`，無法單靠此分數排除訓練資料污染。
- **錯誤與對照題：** 逾時、錯誤或無法擷取整數的題目仍留在分母並計為答錯；兩個 family 各有 10 題對照題（`overtime_pay` 的 `W0`、`annual_leave_days` 的 `S0`），不計入 accuracy，另報 `control_pass`。

結果與互動試算器見官網：https://taiwaneval.org/datasets/laborcalc-tw

模型作答的原始紀錄並不公開。`eval/scores/<release>/` 下的逐題得分表，記錄了每個評測目標在各題中擷取出的整數答案、對錯結果與錯誤歸因，分數也是由這張表重新計算而來。

資料按層級組織：bronze 存放法規資料庫開放資料的原樣快照與來源紀錄；silver 包含法條的逐條盤點、人工複核決定，以及各項規則 family（規格、Python 與 JavaScript 兩份獨立實作、題目模板、抽樣器與常見錯誤規則）；gold 收錄產生的題集，以及記錄各檔案 sha256 的 manifest；index 則彙整各評測目標的分數。

使用與解讀時需注意幾項限制：本 release 僅涵蓋 2 個規則 family；對外僅釋出 public 題集，private 題集並不公開；每個評測目標在每個 family 都只執行過一次，因此沒有多次執行的變異數據；錯誤歸因僅代表數字上與某個錯誤規則吻合，並不代表模型實際如此推理。此外，這些規則是為評測而設計的法規模型，並非法律意見。

依《著作權法》第 9 條規定，法條並非著作權標的，原文取自法務部全國法規資料庫的開放資料。
