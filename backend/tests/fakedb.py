"""内存假库：实现 infra.db.Session 的 one/all/execute 接口，覆盖本应用用到的 SQL 形状。

仅用于测试投影版本编排，不追求通用 SQL 兼容性。
"""
import re

NOW = "2026-12-01 00:00:00"
PK = {
    "teaching_casts": ("code",),
    "foam_slots": ("code",),
    "fill_seals": ("code",),
    "projection_versions": ("code",),
    "jaw_states": ("jaw",),
    "projection_training_sets": ("version_code", "cast_code", "role"),
}
COLUMNS = {
    "projection_versions": ("code", "jaw", "status", "parent_version",
                            "active_at_submit", "artifact", "review_report",
                            "created_at", "updated_at"),
    "jaw_states": ("jaw", "active_version"),
    "projection_training_sets": ("version_code", "cast_code", "role", "span_mm",
                                 "depth_mm", "crown_mm", "heel_mm", "mass_g"),
    "teaching_casts": ("code", "title", "jaw", "span_mm", "depth_mm",
                       "crown_mm", "heel_mm", "mass_g"),
    "foam_slots": ("code", "chest", "jaw", "span_mm", "depth_mm", "crown_mm",
                   "heel_mm", "mass_g", "allowance_mm"),
    "fill_seals": ("code", "cast_code", "slot_code", "previous_slot",
                   "state", "site", "updated_at"),
}


class _Conn:
    pass


_Conn.__module__ = "pymysql.connections"  # 让 _is_mysql() 走 MySQL 分支


class FakeSession:
    def __init__(self):
        self.connection = _Conn()
        self.tables = {name: {} for name in PK}

    # ---- 工具 ----------------------------------------------------------
    @staticmethod
    def _key(table, row):
        cols = PK[table]
        return tuple(row[c] for c in cols) if len(cols) > 1 else row[cols[0]]

    def _insert(self, table, cols, values, upsert=None):
        row = {name: None for name in COLUMNS[table]}
        row.update({c: v for c, v in zip(cols, values, strict=True)})
        row.setdefault("created_at", NOW)
        row.setdefault("updated_at", NOW)
        key = self._key(table, row)
        store = self.tables[table]
        if key in store and upsert is not None:
            for col, val in upsert.items():
                store[key][col] = val
        else:
            store[key] = row

    def _match(self, table, where_sql, params, idx):
        rows = list(self.tables[table].values())
        if not where_sql:
            return rows, idx
        for term in re.split(r"\s+AND\s+", where_sql.strip()):
            term = term.strip()
            in_match = re.match(r"(\w+)\s+IN\s*\(([^)]*)\)", term)
            if in_match:
                col, placeholders = in_match.groups()
                count = placeholders.count("%s")
                wanted = params[idx:idx + count]
                idx += count
                rows = [r for r in rows if r[col] in wanted]
                continue
            col, value = (part.strip() for part in term.split("=", 1))
            if value == "%s":
                wanted = params[idx]
                idx += 1
            else:
                wanted = value.strip("'")
            rows = [r for r in rows if r[col] == wanted]
        return rows, idx

    @staticmethod
    def _order(rows, order_sql):
        if not order_sql:
            return rows
        cols = [part.strip().split()[0].split(".")[-1] for part in order_sql.split(",")]
        return sorted(rows, key=lambda r: tuple(r[c] for c in cols))

    # ---- Session 接口 ---------------------------------------------------
    def one(self, sql, params=()):
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def all(self, sql, params=()):
        sql = sql.strip().rstrip(";").strip()
        sql = sql.removesuffix(" FOR UPDATE")
        count_match = re.search(r"COUNT\(\*\)\s+AS\s+(\w+)", sql)
        table = re.search(r"(?:FROM|INTO|UPDATE)\s+(\w+)", sql).group(1)
        where_m = re.search(r"WHERE\s+(.*?)(?:\s+ORDER BY|$)", sql)
        where_sql = where_m.group(1).strip() if where_m else ""
        order_m = re.search(r"ORDER BY\s+(.+)$", sql)
        rows, _ = self._match(table, where_sql, list(params), 0)
        if count_match:
            return [{count_match.group(1): len(rows)}]
        return self._order(rows, order_m.group(1) if order_m else "")

    def execute(self, sql, params=()):
        sql = sql.strip().rstrip(";").strip()
        params = list(params)
        insert_m = re.match(
            r"INSERT INTO\s+(\w+)\s*\(([^)]*)\)\s*VALUES\s*\(([^)]*)\)(.*)$", sql, re.S)
        if insert_m:
            table, cols_sql, values_sql, tail = insert_m.groups()
            cols = [c.strip() for c in cols_sql.split(",")]
            values = []
            for token in [t.strip() for t in values_sql.split(",")]:
                if token == "%s":
                    values.append(params.pop(0))
                elif token.upper() == "NULL":
                    values.append(None)
                else:
                    values.append(token.strip("'"))
            upsert = None
            dup_m = re.search(r"ON DUPLICATE KEY UPDATE\s+(.+)$", tail, re.S)
            if dup_m:
                upsert = {}
                for assignment in dup_m.group(1).split(","):
                    col, val = (part.strip() for part in assignment.split("=", 1))
                    if val.startswith("VALUES("):
                        ref = re.search(r"VALUES\((\w+)\)", val).group(1)
                        upsert[col] = dict(zip(cols, values, strict=True))[ref]
                    elif val.upper() == "CURRENT_TIMESTAMP":
                        upsert[col] = NOW
                    elif val == col:
                        upsert[col] = None  # 占位，下面恢复原值
                    else:
                        upsert[col] = val.strip("'")
                # col=col 形式表示不改值
                for col in list(upsert):
                    if upsert[col] is None:
                        upsert.pop(col)
            self._insert(table, cols, values, upsert)
            return 1
        update_m = re.match(r"UPDATE\s+(\w+)\s+SET\s+(.+?)\s+WHERE\s+(.+)$", sql, re.S)
        if update_m:
            table, set_sql, where_sql = update_m.groups()
            assignments = {}
            for assignment in set_sql.split(","):
                col, val = (part.strip() for part in assignment.split("=", 1))
                if val == "%s":
                    assignments[col] = params.pop(0)
                elif val.upper() == "CURRENT_TIMESTAMP":
                    assignments[col] = NOW
                else:
                    assignments[col] = val.strip("'")
            rows, _ = self._match(table, where_sql, params, 0)
            for row in rows:
                row.update(assignments)
            return len(rows)
        raise AssertionError(f"FakeSession 不支持的 SQL: {sql}")


class FakeTx:
    def __init__(self, session):
        self.session = session

    def __call__(self):
        return self

    def __enter__(self):
        return self.session

    def __exit__(self, *exc):
        return False
