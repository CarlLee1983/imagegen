---
name: imagegen
description: Call the local imagegen CLI to Generate or Edit an image through the image API. Use when an Agent needs a direct Generate or Edit call with a chosen Model and output format, a written output file, and one success JSON line. Game-asset production still goes through Forge generate2dmedia.
---

# imagegen

用本機 CLI 直接呼叫生圖 API，做 Generate 或 Edit。遊戲素材製作仍走 Forge 的 `generate2dmedia`。

## 何時使用

需要指定 Model、output format、輸出路徑，並從 stdout 讀一行結果時，走這支 CLI。

## 呼叫

需要 Python 3.12+。入口：

```bash
python3 /Users/carl/Dev/Carl/imagegen/imagegen.py --prompt "TEXT" --output /absolute/path/out.png
```

長 prompt 改用檔案：

```bash
python3 /Users/carl/Dev/Carl/imagegen/imagegen.py --prompt-file /absolute/path/prompt.txt --output /absolute/path/out.png
```

Edit：加上一張或多張 `--ref`。沒有 `--ref` 就是 Generate。

```bash
python3 /Users/carl/Dev/Carl/imagegen/imagegen.py --prompt "TEXT" --ref /absolute/path/ref.png --output /absolute/path/out.png
```

金鑰只從環境變數 `OPENAI_API_KEY` 讀取。

完成條件：程序結束後，成功則 stdout 恰好一行 JSON 且輸出檔存在；失敗則 exit 非 0，stderr 一行錯誤。

## 契約

- `--prompt` 與 `--prompt-file` 必須恰好給一個。
- `--output` 必填。副檔名必須符合 output format：`.png`、`.jpg` 或 `.jpeg`、`.webp`、`.gif`、`.svg`。
- `--ref` 可重複，最多 16 張。
- `--force` 才會覆寫已存在的輸出檔。
- `--transparent` 只能搭配 `png`、`webp`、`svg`。
- `--help` 列出旗標、formats 與 Models。

預設：Model `gpt-image-2.6-sunburst`，format `png`，size `1024x1024`，quality `auto`。

允許的 format：`png`、`jpeg`、`webp`、`gif`、`svg`。

允許的 Model：

- `gpt-image-1-mini`
- `gpt-image-1.5`
- `gpt-image-2`
- `gpt-image-2-2026-04-21`
- `gpt-image-2.5-sunburst`
- `gpt-image-2.5-sunburst-2026-09-08`
- `gpt-image-2.5-flare`
- `gpt-image-2.5-flare-2026-09-08`
- `gpt-image-2.6-sunburst`
- `gpt-image-2.6-flare`
- `chatgpt-image-latest`

`--model`、`--format`、`--size`、`--quality` 可覆寫預設。

## 讀結果

成功時解析 stdout 那一行 JSON。欄位：`status`、`path`、`model`、`format`、`sha256`、`usage`。`path` 是絕對路徑。`model` 與 `format` 是這次實際使用的值。`usage` 在 Provider 沒回傳時為 `null`。用 `path` 打開輸出檔，並用 `sha256` 核對檔案內容。

失敗時看 exit code 與 stderr 那一行。stdout 不會有成功 JSON。
