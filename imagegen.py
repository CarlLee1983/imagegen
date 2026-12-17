"""imagegen — 生圖 CLI 入口。

此檔案使用 Python 3.6+ 可解析的語法；版本門檻通過後
才 import imagegen_lib（後者可用 3.12+ 語法）。
"""
import sys

# 版本門檻：必須在 import imagegen_lib 之前執行
if sys.version_info < (3, 12):
    sys.stderr.write(
        f"imagegen 需要 Python 3.12 或更新版本"
        f"（目前：{sys.version_info.major}.{sys.version_info.minor}）\n"
    )
    sys.exit(1)

from imagegen_lib.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
