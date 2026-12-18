---
name: astrophoto-management
description: Discover available AstroPhoto operations and safely inspect their results on the connected local instance.
---

# AstroPhoto management

1. Call `usage_guide` with `{}` for current instructions and available categories.
2. Call `list_tool_categories` with `{}`. If the list is empty, report that there are no available business operations. Do not try a write to verify the connection.
3. Choose a returned category and call `list_category_tools` with `{"category":"<category>"}`. Replace placeholders with the actual names returned by discovery.
4. Read the operation's inputSchema, outputSchema and annotations. For a requested operation use `call_tool` with `{"name":"<tool>","arguments":{}}`. Supply the required fields inside arguments. Never call a business tool directly.
5. Check the error flag and returned data before reporting success. Respect required confirmations. After a conflict, read the current record and retain the user's edits. If a write outcome is uncertain, verify it on the original instance before any retry. Report the request ID when troubleshooting.

Refresh discovery after a permission, capability or connection change.
