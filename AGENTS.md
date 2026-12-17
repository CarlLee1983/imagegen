# AGENTS.md

`imagegen` 是給能跑 shell 的本機 agent 與使用者自己呼叫的生圖 CLI。第一版固定走 OpenAI；內部保留可替換 Provider 的介面。呼叫契約見 `.agents/skills/imagegen/SKILL.md`。

呼叫方式：`python3 /Users/carl/Dev/Carl/imagegen/imagegen.py ...`。需要 Python 3.12+。程式只使用標準庫。開發與測試可用 `uv`，但呼叫不以 `uv` 為前提。

金鑰只從環境變數 `OPENAI_API_KEY` 讀取。不要把金鑰寫進 prompt、文件或輸出。

遊戲素材流程仍走 Forge 的 `generate2dmedia`；這支工具負責直接呼叫生圖 API。

## Agent skills

### Issue tracker

Issues 與 spec 以 markdown 檔放在 `.scratch/<feature-slug>/`。See `docs/agents/issue-tracker.md`.

### Triage labels

使用五個預設標籤（needs-triage、needs-info、ready-for-agent、ready-for-human、wontfix）。See `docs/agents/triage-labels.md`.

### Domain docs

Single-context：根目錄 `GLOSSARY.md` 與 `docs/adr/`。See `docs/agents/domain.md`.
