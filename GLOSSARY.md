# imagegen

透過生圖 API 產出圖片的 CLI。給能跑 shell 的本機 agent 與使用者自己呼叫。

## Language

**imagegen**:
本專案的 CLI 與 repo。呼叫端用它做 Generate 或 Edit，並從 stdout 讀一行結果。
_Avoid_: openai-image, 小工具, wrapper

**Provider**:
提供生圖能力的外部服務，例如 OpenAI。不是某個 Model。
_Avoid_: vendor, backend, engine

**Model**:
某個 Provider 底下實際執行 Generate 或 Edit 的模型識別。
_Avoid_: provider, engine

**Generate**:
沒有 Reference image、只依文字 prompt 產出一張圖的操作。
_Avoid_: txt2img, create, draw

**Edit**:
帶一張或多張 Reference image、再依 prompt 產出一張圖的操作。
_Avoid_: img2img, inpaint, remix

**Reference image**:
Edit 的輸入圖。呼叫端可提供多張，第一版上限為 16。
_Avoid_: mask, markup, attachment

**output format**:
一次 Generate 或 Edit 寫出的檔案格式。第一版可選 png、jpeg、webp、gif、svg，預設 png。
_Avoid_: mime, extension, file type

**Agent**:
能在本機跑 shell 指令的 AI 呼叫端，包含 GameRepo 裡的 coding agent。
_Avoid_: user, bot, client
