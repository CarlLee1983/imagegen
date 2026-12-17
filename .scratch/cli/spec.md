# imagegen CLI

Status: ready-for-agent

## Problem Statement

Agent 需要一個穩定、可腳本化的方式，透過生圖 API 做 Generate 與 Edit。現有 Forge 流程服務遊戲素材，而且預設模型落後；這台環境也還沒有一支給 Agent 直接呼叫、輸出一行可解析結果的專用 CLI。呼叫端不應自己拼 HTTP、處理 base64，或從對話裡猜輸出檔在哪。輸出格式與 Model 應由呼叫端選擇，而不是鎖死成單一 PNG 或單一模型。

## Solution

提供名為 imagegen 的本機 CLI。Agent 或使用者用 Python 3.12+ 執行入口，傳入 prompt 與輸出位置；沒有 Reference image 就 Generate，有 Reference image 就 Edit。呼叫端可選 Model 與輸出格式。成功時把一個輸出檔寫到指定位置，stdout 只印一行 JSON；失敗時 stderr 一行錯誤並以非 0 結束。第一版固定走 OpenAI Provider，金鑰只從環境變數讀取。內部以 Provider 介面隔離 Generate / Edit，之後可新增其他 Provider，但 CLI 現在不暴露 Provider 選擇。

## User Stories

1. As an Agent, I want to Generate an image from a text prompt, so that I can create a new asset without calling the HTTP API myself
2. As an Agent, I want to Edit with one or more Reference images, so that I can keep a character or style consistent
3. As an Agent, I want a single command for both Generate and Edit, so that I do not have to remember subcommands
4. As an Agent, I want the command to choose Edit automatically when Reference images are present, so that the call shape stays small
5. As an Agent, I want to pass the prompt as an argument, so that short prompts are easy to send
6. As an Agent, I want to pass the prompt from a file, so that long prompts are not mangled by the shell
7. As an Agent, I want the CLI to reject a call that has both prompt sources or neither, so that the request is unambiguous
8. As an Agent, I want to name the output path, so that I know exactly where the output file will be written
9. As an Agent, I want success to print one JSON line on stdout, so that I can parse the result without scraping prose
10. As an Agent, I want that JSON to include status, absolute path, model, format, sha256, and usage, so that I can verify the file, see which Model and format were used, and see token usage when the API returns it
11. As an Agent, I want usage to be null when the API omits it, so that missing usage is not treated as a crash
12. As an Agent, I want failures to write one error line to stderr and exit non-zero, so that I can stop the workflow immediately
13. As an Agent, I want a missing API key to fail immediately, so that I do not send an unauthenticated request
14. As an Agent, I want the CLI to refuse to overwrite an existing output file unless force is set, so that a previously accepted image is not silently replaced
15. As an Agent, I want to choose the Model from the current OpenAI image Model list, so that I can pick a faster or more detailed Model
16. As an Agent, I want a default Model suited to detailed work and precise Edits, so that game-art calls start from a strong default
17. As an Agent, I want an unknown or retired Model to fail before any paid request, so that a typo does not spend credit
18. As an Agent, I want to set size and quality, so that I can match the target canvas
19. As an Agent, I want to request a transparent background, so that sprites can drop onto a scene without a keyed backdrop
20. As an Agent, I want to choose the output format, so that I can request png, jpeg, webp, gif, or svg
21. As an Agent, I want the default output format to stay png, so that an omitted format still produces a lossless still
22. As an Agent, I want each call to produce exactly one output file, so that I do not have to pick among multiple outputs
23. As an Agent, I want the output path extension to match the chosen format, so that a later step does not open the wrong file type
24. As an Agent, I want a transparent request with a format that cannot carry transparency to fail before any paid request, so that I do not receive an opaque file
25. As an Agent, I want at most 16 Reference images, so that the Edit request stays within the Provider limit
26. As an Agent, I want more than 16 Reference images to fail before any paid request, so that I do not waste a call
27. As an Agent, I want invalid size, quality, format, Model, or missing files to fail before any paid request, so that mistakes stay local
28. As an Agent, I want HTTP to time out after a bounded wait, so that a hung Provider cannot stall the session forever
29. As an Agent, I want Provider errors to surface as a short stderr line, so that I can decide whether to change the prompt or stop
30. As an Agent, I want a gif or svg request that the account cannot serve to fail with the Provider error, so that missing preview access is visible
31. As an Agent, I want the API key never to appear in stdout, stderr, or the output file, so that logs stay safe
32. As an Agent, I want a skill that tells me when to use imagegen and the exact contract, so that I do not invent flags
33. As an Agent working in GameRepo, I want a pointer to that skill and CLI, so that a GameRepo session can find the tool
34. As the owner, I want to run the same CLI myself, so that I can smoke-test after providing a key
35. As the owner, I want to supply only the API key, so that I do not have to finish the tool
36. As the owner, I want automated tests not to call the live API, so that contract checks do not spend credit
37. As the owner, I want a later live smoke Generate after I provide the key, so that the real Provider path is proven once
38. As a future maintainer, I want Generate and Edit to go through a Provider interface, so that a second Provider can be added without rewriting the CLI contract
39. As a future maintainer, I want the first version to ship only the OpenAI Provider, so that unused Providers are not half-implemented
40. As a future maintainer, I want an unsupported generic option to fail loudly, so that a later Provider cannot silently ignore size, quality, transparency, format, or Model
41. As a user on another machine, I want the CLI to run with Python 3.12+ and the standard library only, so that I do not need Bun, Node, or a package install
42. As a user, I want development and tests to be runnable with uv on the owner's machine, so that local workflow stays consistent without making uv a runtime requirement
43. As an Agent, I want Python older than 3.12 to fail with a clear error, so that I do not debug mysterious syntax failures
44. As an Agent, I want help output to list the supported flags, formats, and Models, so that I can recover from a forgotten contract
45. As an Agent, I want GameRepo's existing Forge asset pipeline to remain the path for game-asset production, so that imagegen does not silently replace that workflow
46. As an Agent, I want the result path to be absolute, so that a later step can open the file regardless of cwd

## Implementation Decisions

- Build a new standalone imagegen project. Do not put the CLI inside GameRepo or inside any game repo.
- Expose one command. No Generate/Edit subcommands. Presence of one or more Reference images selects Edit; absence selects Generate.
- Require an output path, and exactly one of an inline prompt or a prompt file.
- Support Model choice, output format choice, size, quality, transparent background, and force overwrite. Defaults: Model `gpt-image-2.6-sunburst`, format `png`, size `1024x1024`, quality `auto`.
- Output format is one of `png`, `jpeg`, `webp`, `gif`, or `svg`. These are the formats on the current OpenAI Image API reference for Generate and Edit. An unknown format fails before contacting the Provider.
- The output path extension must match the chosen format: `.png`, `.jpg` or `.jpeg`, `.webp`, `.gif`, or `.svg`. A mismatch fails before contacting the Provider.
- Model must be one of the current non-retired OpenAI image Models: `gpt-image-1-mini`, `gpt-image-1.5`, `gpt-image-2`, `gpt-image-2-2026-04-21`, `gpt-image-2.5-sunburst`, `gpt-image-2.5-sunburst-2026-09-08`, `gpt-image-2.5-flare`, `gpt-image-2.5-flare-2026-09-08`, `gpt-image-2.6-sunburst`, `gpt-image-2.6-flare`, and `chatgpt-image-latest`. This list is the Generate and Edit reference enums as of 2026-12-17, excluding models the same pages mark shut down or retired. An unknown, shut down, or retired Model fails before contacting the Provider.
- Transparent background is allowed with `png`, `webp`, or `svg`. Transparent background with `jpeg` or `gif` fails before contacting the Provider.
- GIF uses the Provider defaults for frame count and frame duration. Do not add frame-count or frame-duration flags in the first version.
- SVG omits an author-model override and uses the Provider default. If the account requires an author model, the Provider error is surfaced.
- GIF and SVG may require model or project preview access. The CLI still offers those formats. A Provider rejection is a normal failure.
- Produce exactly one output file. Do not expose image count, streaming, mask, or markup.
- Allow up to 16 Reference images. Reject a 17th before contacting the Provider.
- Read the API key only from the OPENAI_API_KEY environment variable. Do not load dotenv files. Do not accept a key flag. Do not write the key to any output.
- Use a 300 second HTTP timeout.
- On success, write the output file to the output path and print exactly one JSON object to stdout with status, absolute path, model, format, sha256, and usage. usage is null when absent. model and format are the values actually used.
- On failure, print one error line to stderr and exit non-zero. Do not print a success JSON object.
- If the output path already exists and force is not set, fail without contacting the Provider.
- Require Python 3.12 or newer. Implement with the standard library only. uv may be used for local development and tests, but invoking the CLI must not require uv.
- Keep a Provider interface with Generate and Edit operations. Ship only the OpenAI Provider. Do not add a Provider flag or a plugin loader.
- The generic request includes prompt, Reference images, size, quality, transparency, format, and Model. If a Provider cannot honor a requested generic option, fail; do not ignore it or silently substitute another behavior.
- First-version runtime always uses the OpenAI Provider.
- Add a thin skill in the imagegen project that documents when to use the CLI, the contract, the allowed Models and formats, how to read success JSON, how to detect failure, and that the key comes only from the environment. Do not put prompt-writing guidance in the skill. Do not add MCP.
- Add a pointer in GameRepo's agent instructions to the imagegen skill and CLI.
- Keep Forge's generate2dmedia as the game-asset pipeline. imagegen is the direct image-API CLI.
- Document the public invocation as running the imagegen entry with python3. Do not require a global install.

## Testing Decisions

- A good test checks external behavior only: exit code, stdout JSON, stderr error text, output file bytes and sha256, and the HTTP request a fake server received. Tests must not depend on Provider internals, private helpers, or a live OpenAI call.
- Test at the single CLI process seam. Invoke the entry with python3, and when a Provider call is required point HTTP at a local fake server.
- Cover Generate success, Edit success with Reference images, success JSON shape, default Model and format, an explicit Model and each allowed format, missing key, invalid arguments, unknown Model, unknown format, output-extension mismatch, transparent background with jpeg or gif, refusal to overwrite without force, force overwrite, Python version failure if it can be simulated at the process boundary, and the Generate versus Edit request shapes.
- Fake-server checks assert that the Provider request carries the chosen Model and output format.
- There is no prior art in this new repo. Follow the same external-behavior rule used by other local agent CLIs: one command in, observable outputs out.
- After the owner provides OPENAI_API_KEY, run one manual live Generate as a smoke check. That smoke check is not part of the automated suite. The default smoke path remains one PNG from the default Model.

## Out of Scope

- MCP server
- Provider flag, plugin loader, or a second Provider implementation
- Mask, markup, multi-image count, streaming, complexity, GIF frame controls, SVG author-model selection, and Responses API multi-turn editing
- Reading dotenv files or accepting the API key on the command line
- Replacing Forge generate2dmedia
- Installing a global skill or a global imagegen executable
- Live OpenAI calls in automated tests
- Prompt-writing guides inside the skill
- Accepting shut down or retired Models, including `gpt-image-1`, `dall-e-2`, and `dall-e-3`

## Further Notes

- The owner will provide OPENAI_API_KEY. Implementation does not include key provisioning.
- Confirmed testing seam: the CLI process boundary only.
- Glossary terms to keep using: imagegen, Provider, Model, Generate, Edit, Reference image, output format, Agent.
- The OpenAI GPT-Image-2.6 prompting table says Generate also supports svg and gif, while the Image generation guide and the Edit reference list those formats on both endpoints. The first version offers gif and svg for both Generate and Edit, matching the API reference. A Provider rejection remains a failure.
- The allowed Model list is a snapshot of the 2026-12-17 API reference. A later Model is added only by updating that list.
- ADRs for the Provider seam, the Python standard-library choice, and the imagegen/Forge split were identified during grilling and are not written unless the owner asks.
