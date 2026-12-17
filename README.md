# imagegen

本機生圖 CLI。給能跑 shell 的 agent 與使用者自己呼叫，透過 OpenAI Image API 做 Generate 或 Edit。一次呼叫寫出一個檔案，成功時 stdout 只有一行 JSON。

遊戲素材製作仍走 Forge 的 `generate2dmedia`。這支工具負責直接呼叫生圖 API。

## 需求

- Python 3.12 或更新版本
- 只用標準庫，呼叫時不需要安裝套件
- 環境變數 `OPENAI_API_KEY`

## 金鑰

CLI 只讀行程裡的 `OPENAI_API_KEY`。它不會載入 `.env`，也不接受金鑰旗標。

```bash
cp .env.example .env
# 編輯 .env，填入 OPENAI_API_KEY
set -a
source .env
set +a
```

`.env` 已被 git 忽略。不要把金鑰寫進 prompt、文件或輸出。

## 呼叫

在 repo 根目錄：

```bash
python3 imagegen.py --prompt "a small red cube on a white background" --output /tmp/out.png
```

長 prompt 改用檔案：

```bash
python3 imagegen.py --prompt-file /tmp/prompt.txt --output /tmp/out.png
```

沒有 `--ref` 就是 Generate。加上一張或多張 `--ref` 就是 Edit，最多 16 張：

```bash
python3 imagegen.py --prompt "make the cube blue" --ref /tmp/out.png --output /tmp/edited.png
```

`--help` 列出旗標、format 與 Model。

## 預設與選項

| 項目 | 預設 | 說明 |
| --- | --- | --- |
| Model | `gpt-image-2.6-sunburst` | 可用 `--model` 覆寫，清單見 `--help` |
| format | `png` | `png`、`jpeg`、`webp`、`gif`、`svg` |
| size | `1024x1024` | `auto` 或 `WIDTHxHEIGHT` |
| quality | `auto` | `low`、`medium`、`high`、`xhigh`、`max`、`auto` |

輸出副檔名必須符合 format。jpeg 可用 `.jpg` 或 `.jpeg`。`--transparent` 只能搭配 `png`、`webp`、`svg`。輸出檔已存在時，要加 `--force` 才會覆寫。

## 結果

成功時 exit 0，stdout 恰好一行 JSON，欄位是 `status`、`path`、`model`、`format`、`sha256`、`usage`。`path` 是絕對路徑。`usage` 在 Provider 沒回傳時為 `null`。

失敗時 exit 非 0，stderr 一行錯誤，stdout 沒有成功 JSON。

## 測試

自動化測試不呼叫 live API：

```bash
python3 -m unittest discover -s tests
```

## Agent

呼叫契約見 [`.agents/skills/imagegen/SKILL.md`](.agents/skills/imagegen/SKILL.md)。專案規則見 [`AGENTS.md`](AGENTS.md)。

## License

MIT。見 [LICENSE](LICENSE)。
