# Sakila NL2SQL SQL 规则

## 1. SQL 方言

- 使用 MySQL 语法。
- 日期转天：`DATE(table.column)`。
- 日期转月：`DATE_FORMAT(table.column, '%Y-%m')`。
- 时间差：`TIMESTAMPDIFF(unit, start_time, end_time)`。
- `film.special_features` 是 SET 字段，判断包含值时使用 `FIND_IN_SET('Trailers', film.special_features)`。

## 2. 只读限制

只允许：

```sql
SELECT ...
WITH ... SELECT ...
```

禁止：

```text
INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, TRUNCATE, MERGE, CALL, EXEC, GRANT, REVOKE
```

禁止多语句，SQL 中不允许出现分号后继续执行第二条语句。

## 3. 表和字段限制

- 只能使用 `permissions.json` 中允许的表。
- 禁止查询 `staff.password`、`staff.picture`、`address.phone`。
- `customer.email` 和 `staff.email` 如需展示必须脱敏；聚合查询一般不要选择邮箱字段。
- 禁止 `SELECT *`，必须显式写字段。

## 4. 指标口径

- 收入、营收、销售额统一使用：`SUM(payment.amount)`。
- 收入类问题默认时间字段：`payment.payment_date`。
- 租赁类问题默认时间字段：`rental.rental_date`。
- 新增客户类问题默认时间字段：`customer.create_date`。
- 库存、影片数这类存量指标通常不需要时间筛选。

## 5. JOIN 规则

- 只能使用 `joins.json` 中的白名单 JOIN。
- 不允许模型凭字段名自由猜 JOIN。
- 从收入分析到影片分类的推荐路径：
  `payment -> rental -> inventory -> film -> film_category -> category`。
- 从客户分析到城市/国家的推荐路径：
  `customer -> address -> city -> country`。
- 从门店分析到城市/国家的推荐路径：
  `store -> address -> city -> country`。

## 6. LIMIT 规则

- 明细查询必须加 `LIMIT`，默认不超过 200。
- TopN 查询必须加 `LIMIT`，默认 10。
- 聚合查询可以不加 LIMIT，但如果有 GROUP BY，建议加 `ORDER BY metric DESC LIMIT 50`。

## 7. 空值和除零

- 比率指标必须用 `NULLIF(denominator, 0)` 防止除零。
- 平均租赁时长必须过滤：`rental.return_date IS NOT NULL`。

## 8. 输出规范

SQL Generator 必须输出 JSON：

```json
{
  "sql": "SELECT ...",
  "used_tables": [],
  "used_metrics": [],
  "used_dimensions": [],
  "explanation": "...",
  "confidence": 0.0
}
```
