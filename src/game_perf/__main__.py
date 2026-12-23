"""Chạy app: python -m game_perf"""

import sys
import traceback


def main() -> int:
    try:
        from game_perf.ui.app import run
        return run(sys.argv)
    except Exception:
        # Chạy bằng pythonw không có cửa sổ console: ghi lỗi ra file để còn biết vì sao.
        text = traceback.format_exc()
        try:
            from game_perf.core.paths import data_dir
            (data_dir() / "loi-khoi-dong.txt").write_text(text, encoding="utf-8")
        except Exception:
            pass
        print(text, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
