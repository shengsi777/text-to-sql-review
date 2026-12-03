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

The repository currently contains the project plan. The runner and evaluation commands will be added with their implementations.
