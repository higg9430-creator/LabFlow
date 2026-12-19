"""手动执行幂等结构升级：python -m scripts.migrate_db。"""
from app.db import init_db


def main() -> None:
    applied = init_db()
    if applied:
        print("本次执行的升级：", ", ".join(applied))
    else:
        print("数据库结构已是最新，无需迁移。")


if __name__ == "__main__":
    main()
