"""本地一键：核查 → 聚合 → 校验公开数据。任一步失败即停止。

用法（项目根目录）：python -m pipeline.run_all
"""
import sys

from . import aggregate, checks, dashboard_pages, evidence_pages, prepare, validate_site


def main() -> int:
    print("== 1/3 数据核查")
    snapshot = prepare.Snapshot()
    results = checks.run_checks(snapshot)
    if checks.main(results) != 0:
        print("核查未通过，停止。先处理 FAIL/CHANGED 并更新文档。")
        return 1
    print("== 2/3 生成中间表与公开 JSON")
    aggregate.run(snapshot, results)
    print("== 3/3 校验公开 JSON")
    result = validate_site.main()
    if result == 0:
        evidence_pages.main()
        dashboard_pages.main()
    return result


if __name__ == "__main__":
    sys.exit(main())
