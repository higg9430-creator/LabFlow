from app.db import init_db, engine
from sqlalchemy import inspect

def main():
    init_db()
    tables = sorted(inspect(engine).get_table_names())
    print("数据库初始化完成。")
    print(f"数据库表（{len(tables)} 张）：{', '.join(tables)}")

if __name__ == "__main__":
    main()
