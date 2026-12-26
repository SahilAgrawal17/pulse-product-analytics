
import duckdb

con = duckdb.connect()

query = """
SELECT
    COUNT(*) AS shared_session_ids
FROM (
    SELECT user_session
    FROM read_parquet('data/processed/*.parquet')
    GROUP BY user_session
    HAVING COUNT(DISTINCT user_id) > 1
);
"""

result = con.execute(query).df()

print(result.to_string(index=False))

con.close()
