# MCP Chat (Ollama edition)

A command-line chat app that talks to a **local LLM through [Ollama](https://ollama.com)** and uses the **Model Context Protocol (MCP)** to read and edit documents and fetch news.

- Chat with a local model in your terminal.
- Mention documents with `@name` to include their contents in your question.
- Run MCP prompts with `/command` (for example `/format plan.md`).
- The model can call MCP tools (`read_doc_contents`, `edit_document`, `search_news`, `get_top_headlines`) on its own.
- Ask for news (for example "top technology headlines") and the model uses the GNews API.
- Optionally connect extra MCP server scripts.

The chat itself runs locally. The news tools need internet access and a free [GNews](https://gnews.io/) API key.

## How it works

```
main.py ── starts ──► mcp_server.py   (document store + GNews tools, resources, prompts)
   │
   └── DocChat / TerminalApp ──► LLMService ──► Ollama (local model)
```

| File | Purpose |
|---|---|
| `main.py` | Entry point. Starts the MCP server and the chat UI. |
| `mcp_server.py` | MCP server holding the sample documents and the GNews tools. |
| `mcp_client.py` | `MCPConnection`, a small wrapper around an MCP client session. |
| `core/claude.py` | `LLMService`, the Ollama adapter (the filename is kept for history). |
| `core/chat.py` | Chat loop that handles tool calls. |
| `core/cli_chat.py` | Handles `@` mentions and `/` commands. |
| `core/cli.py` | Terminal UI with auto-complete. |
| `core/tools.py` | Finds and runs MCP tools. |

## Prerequisites

- **Python 3.10 – 3.13** (check with `python3 --version`)
- **Ollama** installed and running
- A downloaded model that supports **tool calling** (for example `qwen3`, `llama3.1` or `llama3.2`)
- About 5 GB of free disk space for a small model
- A free **GNews API key** from <https://gnews.io/> (only for the news tools)

## Step-by-step setup

### 1. Get the project

Open a terminal and go to the project folder:

```bash
cd path/to/cli_project_COMPLETE
```

### 2. Install Ollama

- **macOS / Windows:** download the installer from <https://ollama.com/download>.
- **Linux:**
  ```bash
  curl -fsSL https://ollama.com/install.sh | sh
  ```

Check it works:

```bash
ollama --version
```

### 3. Download a model

```bash
ollama pull llama3.2
```

Any tool-capable model works. Note its exact name (`ollama list` shows installed models).

### 4. Make sure Ollama is running

The desktop app starts it automatically. Otherwise start it in a separate terminal:

```bash
ollama serve
```

Check that it responds:

```bash
curl http://localhost:11434
# Expected output: Ollama is running
```

### 5. Create the `.env` file

In the project root, create a file named `.env`:

```env
OLLAMA_MODEL=llama3.2
# OLLAMA_HOST=http://localhost:11434   # optional, only if Ollama runs elsewhere

# 1 = launch the MCP server with `uv run`
# 0 = launch it with plain `python`
USE_UV=1

# Free key from https://gnews.io/ (needed for search_news / get_top_headlines)
GNEWS_API_KEY=your_gnews_api_key
```

`OLLAMA_MODEL` must match a model from `ollama list`. The app exits with an error if it is empty.

### 6. Install dependencies and run

Pick **one** option.

#### Option A: with uv (recommended)

```bash
pip install uv          # or: brew install uv
uv sync                 # creates .venv and installs everything
uv run main.py
```

Keep `USE_UV=1` in `.env`.

#### Option B: with pip and venv

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install "anthropic<1" "mcp[cli]>=1.8.0,<2" "ollama>=0.6.5" "prompt-toolkit>=3.0.51" "python-dotenv>=1.1.0" httpx
```

Set `USE_UV=0` in `.env`, then run:

```bash
python main.py
```

When you see the `»` prompt, the app is ready.

## Using the app

### Chat

Type a message and press Enter:

```
» What documents do you have?
```

### Mention a document with `@`

Type `@` and press Tab to auto-complete a document name:

```
» Summarise @plan.md
```

### Run a command with `/`

Type `/` to see the available commands:

```
» /format plan.md
```

The model rewrites the document in Markdown using the `edit_document` tool.

### Ask for news

The model calls the GNews tools by itself:

```
» Search news about artificial intelligence
» Show the top technology headlines in the US
```

| Tool | What it does |
|---|---|
| `search_news` | Search articles by keyword (`AND`, `OR`, `NOT`, quoted phrases). Options: language, country, date range, sort order, page. |
| `get_top_headlines` | Top headlines for a category: general, world, nation, business, technology, entertainment, sports, science, health. |

The free GNews plan limits requests per second. If a call fails with a 429 error, wait a moment and try again.

### Exit

Press `Ctrl+C`.

### Sample documents

`deposition.md`, `report.pdf`, `financials.docx`, `outlook.pdf`, `plan.md`, `spec.txt`. They are short text snippets stored in memory, and edits are lost when the app closes.

## Optional: connect more MCP servers

Pass extra server scripts as arguments. Each is launched with `uv run <script>`:

```bash
uv run main.py my_other_server.py
```

## Customising

- **Add documents:** edit the `DOC_STORE` dictionary in `mcp_server.py`.
- **Add tools, resources or prompts:** use the `@server.tool`, `@server.resource` and `@server.prompt` decorators in `mcp_server.py`.
- **Test the server alone:** `uv run mcp_client.py` prints the server's tool list (documents and news tools).
- **Inspect the server in a browser:** `uv run mcp dev mcp_server.py`

## Troubleshooting

| Problem | Fix |
|---|---|
| `Error: OLLAMA_MODEL is empty` | Create `.env` with `OLLAMA_MODEL=<model name>` (step 5). |
| `ConnectError` / connection refused | Ollama is not running. Start it (step 4). |
| `model "xyz" not found` | Run `ollama pull xyz`, or fix the name in `.env`. |
| `does not support tools` | Choose a model that supports tool calling, such as `llama3.2`. |
| `GNEWS_API_KEY environment variable is required` | Add `GNEWS_API_KEY` to `.env` (step 5). |
| `GNews API error 429` | Too many requests per second on the free plan. Wait a second and retry. |
| `VIRTUAL_ENV ... does not match the project environment` | Another project's venv is active. Run `deactivate` (harmless warning, uv uses the project `.venv`). |
| `uv: command not found` | Install uv (`pip install uv`), or use Option B with `USE_UV=0`. |
| `python: command not found` | Use `python3`, or set `USE_UV=1` and run with uv. |
| Slow answers | Use a smaller model, for example `llama3.2:1b`. |
| `No module named ...` | Activate the virtual environment and reinstall dependencies. |
