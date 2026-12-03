# When Is an Extra Check Worth It for Text-to-SQL Agents?

This NLP course project studies whether reviewing a generated SQL query improves execution accuracy enough to justify the extra latency and token cost.

## Experiment

For each question, generate one SQL draft and reuse it across three conditions.

| Condition | What the model sees during review |
| --- | --- |
| Direct generation | The draft is submitted as generated. |
| Self-review | The question, schema and draft SQL. |
| Review with execution feedback | The same inputs plus a database error or a limited result preview. |

Use the SQLite split of [BIRD Mini-Dev](https://github.com/bird-bench/mini_dev). Record the dataset revision and development question IDs. Keep reference SQL in the evaluator. Record final SQL, execution status, model version, latency and token usage for each condition.

## Development

1. Build the read-only SQLite tool and the three baseline strategies. Deliver a reproducible run on a development question.
2. Add error-triggered review and a replay view, then freeze the configuration.
3. Evaluate on held-out questions and report accuracy, fixes, regressions and cost.

## Run the development agent

For the local Windows interface, double-click `打开Agent工作台.cmd` or run `python agent_gui.py` after preparing the data. Select a development question and a saved run to inspect the three strategies. The **运行本题** button makes a new DeepSeek run (up to three requests) and saves its trace under `runs/`. Viewing existing runs is offline. Strict reference matches appear for runs with a `comparison.csv` from the development scorer.

Use Python 3.11 or later and its standard library. Run the commands from the repository directory. The first command fetches the [BIRD Mini-Dev annotations](https://huggingface.co/datasets/birdsql/bird_mini_dev) and one [SQLite database mirror](https://huggingface.co/datasets/prem-research/birdbench). Both files are verified by SHA-256. For an existing download, use `python dev_data.py --check`.

```powershell
python dev_data.py
python run_agent.py --smoke
python -m unittest -v test_agent
```

The smoke command executes a hand-written query for question 4. The tests exercise all three branches with scripted replies. Live predictions require a provider account.

Start the first DeepSeek run from a local terminal. The agent checks `DEEPSEEK_API_KEY` first, then the optional Git-ignored `.env.deepseek` file beside `model_api.py` (one line containing only the key). If neither supplies a key, an interactive terminal prompts for it with hidden input.

```powershell
python run_agent.py --question-id 4 --provider deepseek --model deepseek-flash
```

Replace `--question-id 4` with `--dev` to run development IDs 0 through 9 (up to 30 requests). All ten use california_schools. Exclude IDs 0 through 15 from the later held-out draw because additional questions appeared in the dataset preview during setup. Additional databases are needed for the full evaluation.

Each live run writes a fresh directory under `runs/`, one JSON trace per question. The trace records prompts, returned model ID, SQL, provider token usage when available, request time, database preview time, errors and up to three result rows. The independent evaluator should execute each final SQL against the full database. A successful preview indicates that the query ran.

To compute a strategy's token total, sum the requests in its `call_ids`. Actual billed requests for a question are stored once in `calls`. For latency estimates, include the draft request and that strategy's own review and final preview. The feedback strategy also includes the initial preview time. These measurements cover model requests and limited previews; offline scoring is separate. DeepSeek calls explicitly disable thinking. Both adapters allow 1,024 output tokens and perform no automatic retry.

The Python control flow and SQLite tool were written for this project with AI coding assistance. The [LangChain SQL agent](https://github.com/langchain-ai/text-to-sql-agent) was a conceptual reference. The current code uses Python's SQLite and HTTP modules directly.
