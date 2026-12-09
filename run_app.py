import multiprocessing


def main() -> int:
    # Required before importing GUI/native modules in a frozen Windows build.
    multiprocessing.freeze_support()
    from ups_sizer.__main__ import main as app_main
    return app_main()


if __name__ == "__main__":
    raise SystemExit(main())
