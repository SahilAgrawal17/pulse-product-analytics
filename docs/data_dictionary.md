### Session Identification

A browsing session is identified by the composite key `(user_id, user_session)`.

During data validation, we found:

- 89,693,594 distinct `user_session` values.
- 89,700,869 distinct `(user_id, user_session)` combinations.
- 7,038 session IDs associated with multiple users.

Using `user_session` alone would incorrectly merge activity belonging to different users. Therefore, all session-level aggregations use both `user_id` and `user_session` as the grouping key.