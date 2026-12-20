---
name: astrophoto-projects
description: Organize shared library assets into projects and virtual folders.
---

# Project references

For project inputs, pass category "projects" and the required operation names together to list_category_tools. Use call_tool and actual returned IDs. Read project_get by exact name or project ID. A new project has a root and three editable folders. A folder name carries no processing behavior.

- Read the latest project row_version before changing a folder or membership. Use project_folder_create with the selected parent_id. Use asset_search with project_folder_id for direct positions or project_id for distinct assets across the project.
- Add selected asset_ids with project_add_assets. Pass project_id, folder_id, expected_version and a nonempty list of distinct asset_ids. Report added_count and skipped_count.
- project_remove_asset removes only one position. For project_folder_delete or project_delete show affected folders and positions and obtain confirmation before passing confirmed=true. Never call asset_delete to remove a reference.
- After a conflict or uncertain write read the project and affected locations before proceeding. Do not silently substitute versions.
