# QueryMind

Ask a question in English, inspect the SQL and explore the result. QueryMind includes a React workspace, a FastAPI backend, five related sample tables and a local text-to-SQL engine. It runs without an API key or a Node.js installation.

![QueryMind workspace with monthly revenue and SQL, explanation and plan tabs](docs/workspace.png)

## Start on Windows

1. Install 64-bit Python 3.11 or 3.12 and enable **Add Python to PATH**.
2. [Download the project](https://github.com/codeWithSV7/QueryMind/archive/refs/heads/main.zip) and extract the ZIP.
3. Double-click **Start-QueryMind.bat** in the extracted folder. The first run needs internet access to install packages.
4. Open [localhost](http://127.0.0.1:8000) if your browser does not open automatically. Keep the terminal open. Press Ctrl+C to stop.

PowerShell alternative, without activating a virtual environment:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe start.py
```

On macOS or Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python start.py
```

A guest workspace opens with the synthetic **Northstar Retail** database. Select the guest profile to create an account and keep that history. Existing users can sign in from the header. Accounts live on this installation. Guest sessions expire after seven days.

## A 90-second demo

1. Open **Monthly revenue in 2026**. Switch between a line chart, bar chart and table. The 12 simulated months include ₹254,063 in October.
2. Ask **Show me the best customers**. Select **total spending**. Inspect the join and the paid-order filter in **SQL**, view each clause in **Explain**, and check the database’s execution plan in **Plan**.
3. Ask **Show that as a bar chart**. Bookmark the query and export its displayed rows to CSV.
4. Start a new query. Ask **Show the top five highest-paid employees in the IT department**. Then ask **What is their average salary?** The nested query preserves the previous five-person selection.
5. Try **How many people work in each team?** The TF-IDF classifier maps this paraphrase to a department headcount query.
6. In **Schema**, inspect a table or preview its SQL. Select **Edit SQL** to change a statement and run it again.

The microphone uses browser speech recognition with English (India). Review the transcript before running it. Speech availability depends on your browser and microphone permissions, and the browser may send audio to a speech provider.

## Connect data

- **SQLite** — Sign in, click the database name, and upload a trusted, self-contained SQLite file up to 12 MB. Export a consistent backup first if the source database uses WAL. The server stores a copy. Delete it and its history from the same menu. Simple identifiers, up to 100 base tables and 120 columns per table are supported. Views and virtual tables are excluded. Try “Show 10 rows from marks” or “Average score by section” on a marks table.
- **MySQL** — Configure a dedicated account with SELECT privileges only on the intended application tables. Set `MYSQL_URL=mysql+pymysql://user:password@host:3306/database` and `MYSQL_ACCOUNT_ID` in a local `.env`. Copy the registered account ID from the profile menu. Restart. Only that account gets the server-configured connection. Use MySQL 8 with read-only transactions and statement timeouts. Keep passwords out of Git and URL-encode reserved characters.
- **Data meaning** — Each synthetic order contains one product, a quantity and an amount that already includes the quantity. Revenue means paid order amounts. The initial sample covers 2025 and 2026. Employee salaries are simulated monthly INR figures. No real customer records are included.

## Two query engines

The **built-in engine** combines a small TF-IDF nearest-example model with deterministic SQL templates. It handles the demo’s common sales, customer and workforce questions. For other schemas it supports table previews, counts and basic grouped aggregates. It has limited English coverage and can miss qualifiers. Inspect the SQL before relying on a result. Use the editor or model mode for more complex questions.

**AI model** mode uses an optional OpenAI-compatible chat completions endpoint. Example local setup with Ollama and a downloaded model:

```ini
LLM_URL=http://127.0.0.1:11434/v1/chat/completions
LLM_MODEL=qwen2.5-coder:3b
LLM_KEY=
```

Copy `.env.example` to `.env`, enter the values, start the model server and restart QueryMind. Select **Built-in engine → AI model**. For the example, install Ollama and run `ollama pull qwen2.5-coder:3b` first. A hosted endpoint requires HTTPS and may charge for use. The model sees the question, selected schema, previous SQL and a limited error message for one repair attempt. SQL literals may contain sensitive information. Result rows and connection passwords are not included in the model prompt.

For larger schemas, optional semantic retrieval uses Sentence Transformers and FAISS. Install `requirements-vector.txt`, set `EMBED_MODEL=sentence-transformers/all-MiniLM-L6-v2`, and restart. The first use downloads weights unless a local model folder is supplied. Keyword retrieval remains available if optional components are unavailable.

## Implementation

| Component | Purpose |
| --- | --- |
| React, Tailwind CSS, Plotly | Responsive workspace, visualisations, saved queries, history and CSV |
| FastAPI, PyJWT, scrypt | Session cookies, password hashing, account-scoped history and connections |
| SQLAlchemy | Schema discovery, foreign keys, SQLite and MySQL connections |
| LangGraph | Retrieve relevant tables, handle ambiguity, generate SQL, validate and execute, allow one repair |
| SQLGlot | Parse a single SELECT, restrict functions, reconstruct SQL, explain clauses |
| SQLite and MySQL plans | Display database plan output and heuristic indexing suggestions |

The app enforces read-only query connections and rejects writes, multiple statements, comments, locks, CTEs and unsupported functions. SQLite uses read-only immutable connections, an authorizer and a progress deadline. Results are capped at 200 rows, 60 columns and a payload budget. CSV exports the displayed snapshot. Query history lists the most recent 250 entries per source. Clearing a history entry deletes its saved result. The last query supplies follow-up context, which you can clear in the input.

### Development

The production UI is in `web/dist`. React source is in `web/src`. Rebuild with Node.js 22.12+ after UI changes:

```sh
cd web
npm ci
npm run build
```

For hot reload run the API on port 8000 and use `npm run dev` in `web`. API documentation is at [localhost/docs](http://127.0.0.1:8000/docs). Requests that change state require the `X-QueryMind: 1` header. Run tests in your Python environment from the project root:

```sh
python -m pip install pytest
python -m pytest -q
```

Tests cover the sample queries, follow-ups, the classifier, imported SQLite aggregation, account isolation, limits, blocked SQL and mocked model repair. For Docker:

```sh
docker build -t querymind .
docker run --rm -p 127.0.0.1:8000:8000 -v querymind-data:/data querymind
```

### Scope and privacy

This is a local portfolio application. The `data/` directory contains private account data, an installation secret, query snapshots and database copies. Keep it private. Use trusted sample databases. Before hosting for multiple users, isolate uploaded databases, enforce storage quotas and retention, configure HTTPS, secure cookies, allowed hosts and shared rate limiting, and review access permissions. Optional model, MySQL and vector integrations need testing on the target setup. Frontend library notices are under `web/licenses`.
