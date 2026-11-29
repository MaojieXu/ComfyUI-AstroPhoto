"""Public catalog and project API through the local library authorization boundary."""

import math

from sqlalchemy import func, select

from ..assets import catalog, projects
from ..assets.managed_rename import catalog_edit
from ..assets.library import page, page_limit
from ..assets.deletion_impact import inspect_deletion
from ..assets import managed_delete
from ..assets.library_rules import identifier
from ..core.errors import StorageError
from ..database.catalog_models import CalibrationBinding, CalibrationMaster, Project, ProjectNode, Subframe, SubframeCollection
from ..database.library_models import AssetAttributes, LibraryRecord
from .storage import fields


def filtered_page(rows, query):
    if exact := query.get("exact_name"):
        rows = [row for row in rows if catalog.name_key(row["name"]) == catalog.name_key(exact.strip())]
    if term := query.get("q"):
        rows = [row for row in rows if catalog.name_key(term) in catalog.name_key(row["name"])]
    sort = query.get("sort")
    if sort is not None and sort not in {"name_asc", "name_desc", "created_desc", "updated_desc"}:
        raise StorageError("INVALID_REQUEST")
    if sort in {"name_asc", "name_desc"}:
        rows.sort(key=lambda row: (catalog.name_key(row["name"]), row["id"]), reverse=sort == "name_desc")
    elif sort in {"created_desc", "updated_desc"}:
        rows.sort(key=lambda row: (row[sort.split("_")[0] + "_at_utc"], row["id"]), reverse=True)
    return {**page(rows, query), "total": len(rows)}


def listing_rows(session, kind):
    model = catalog.MODELS[kind]
    query = select(model, LibraryRecord).outerjoin(LibraryRecord, LibraryRecord.id == "catalog_dates_" + model.id)
    if kind == "image_result":
        query = (query.add_columns(AssetAttributes.attributes, CalibrationMaster)
                 .outerjoin(AssetAttributes, AssetAttributes.asset_id == model.id)
                 .outerjoin(CalibrationMaster, CalibrationMaster.id == model.id))
    for row, dates, *image_fields in session.execute(query.order_by(model.id)):
        summary = {**catalog.data(row), **catalog.date_fields(dates)}
        if kind == "calibration_master":
            summary["master_type"] = summary.pop("type")
        if image_fields:
            attrs, master = image_fields
            result_type = catalog.result_type_from_attributes(attrs)
            summary["asset_type"] = result_type
            summary["master_type"] = master.type if master else (
                attrs["master_type"] if result_type == "master_frame" else None)
            if master:
                summary.update({field: getattr(master, field) for field in (*catalog.CAPTURE_PROPERTY_NAMES, "camera_id", "camera_snapshot")})
            elif result_type == "image_result":
                for field in catalog.CAPTURE_PROPERTY_NAMES:
                    summary.pop(field, None)
        yield row, summary


def filter_listing(rows, kind, query):
    if result_type := query.get("asset_type"):
        if kind != "image_result" or result_type not in {"master_frame", "image_result"}:
            raise StorageError("INVALID_REQUEST")
        rows = [row for row in rows if row["asset_type"] == result_type]
    for field in ("frame_type", "master_type", "calibration_state", *catalog.CAPTURE_PROPERTY_NAMES):
        if value := query.get(field):
            if field in {"exposure_seconds", "iso", "gain", "offset", "temperature_c"}:
                try:
                    value = float(value)
                except (ValueError, OverflowError) as exc:
                    raise StorageError("INVALID_REQUEST") from exc
                if not math.isfinite(value):
                    raise StorageError("INVALID_REQUEST")
            rows = [row for row in rows if row.get(field) == value]
    for field in ("equipment", "filter", "camera"):
        if value := query.get(field):
            rows = [row for row in rows if catalog.name_key(
                (row.get(field + "_snapshot") or {}).get("name", "")) == catalog.name_key(value.strip())]
    return rows


def listing(service, _runtime, request, _body):
    kind = catalog.choice(request.match_info["resource"], {*catalog.MODELS, "assets"})
    query = request.query
    if "type" in query or "result_type" in query:
        raise StorageError("INVALID_REQUEST")
    with service.db.session(transaction="read") as session:
        kinds = ("subframe_collection", "video", "image_result") if kind == "assets" else (kind,)
        records, rows = {}, []
        for key in kinds:
            for row, summary in listing_rows(session, key):
                records[row.id] = (key, row)
                rows.append(summary)
        if collection_id := query.get("collection"):
            if kind != "calibration_master":
                raise StorageError("INVALID_REQUEST")
            collection = catalog.require(session, SubframeCollection, collection_id)
            allowed = catalog.binding_types(collection.frame_type)
            bound = set(session.scalars(select(CalibrationBinding.master_id).where(
                CalibrationBinding.collection_id == collection.id)))
            rows = [row for row in rows if row["id"] not in bound and row["master_type"] in allowed]
            capture = catalog.data(collection)
            for row in rows:
                comparison = catalog.comparison(capture, records[row["id"]][1])
                states = {item["status"] for item in comparison.values()}
                row.update(comparison=comparison,
                           status="difference" if "difference" in states else "unknown" if "unknown" in states else "match")
            rows.sort(key=lambda row: (row["status"], catalog.name_key(row["name"]), row["id"]))
        result = filtered_page(filter_listing(rows, kind, query), query)
        items = []
        for summary in result["items"]:
            key, row = records[summary["id"]]
            view = catalog.view(service, session, key, row)
            if kind == "assets":
                view["asset_type"] = summary.get("asset_type", key)
            if "comparison" in summary:
                view.update(comparison=summary["comparison"], status=summary["status"])
            items.append(view)
        return {**result, "items": items}


def detail(service, _runtime, request, _body):
    kind = catalog.choice(request.match_info["resource"], catalog.MODELS)
    with service.db.session(transaction="read") as session:
        row = catalog.require(session, catalog.MODELS[kind], request.match_info["id"])
        return catalog.view(service, session, kind, row, detail=request.query.get("summary") != "1",
                            bindings=request.query.get("bindings") == "1")


def edit(service, _runtime, request, body):
    kind = catalog.choice(request.match_info["resource"], catalog.MODELS)
    optional = ("name", "notes", *catalog.OPTICAL_FIELDS)
    if kind == "subframe_collection":
        optional += ("frame_type", "calibration_state", *catalog.CAPTURE_PROPERTY_NAMES)
    if kind == "calibration_master":
        optional += ("master_type", "camera_id", "source_collection_id", *catalog.CAPTURE_PROPERTY_NAMES)
    if kind == "image_result":
        optional += ("master_type", "camera_id", "source_collection_id", *catalog.CAPTURE_PROPERTY_NAMES)
    fields(body, (), ("revision", *optional))
    with catalog_edit(service, "name" in body) as (session, rename_directories):
        return catalog.update_resource(service, session, kind, request.match_info["id"], body, rename_directories)


def deletion_request(request):
    kind = ("asset_lookup" if request.path.startswith("/astrophoto/v1/library/assets/")
            else request.match_info.get("resource", "subframe_collection"))
    return kind, request.match_info["id"], request.match_info.get("file_id")


def deletion_impact(service, _runtime, request, _body):
    with service.db.session(transaction="read") as session:
        target = managed_delete.deletion_target(session, *deletion_request(request))
        return inspect_deletion(session, *target, files=managed_delete.ManagedDeletion(service, None))


def remove_collection(service, _runtime, request, body):
    fields(body, (), ("revision", "impact_revision"))
    return managed_delete.remove_collection(service, request.match_info["id"], body)


def append_subframes(service, _runtime, request, body):
    from uuid import uuid4
    from ..core.config import load_storage_settings

    fields(body, ("sources",))
    with service.db.session(transaction="read") as session:
        catalog.require(session, SubframeCollection, request.match_info["id"])
    payload = {"sources": body["sources"], "append_collection_id": request.match_info["id"],
               "settings_revision": load_storage_settings(service.root)["revision"], "allow_duplicate": False}
    preview = service.imports.preview(payload)
    operation_id = service.imports.import_assets(
        {**payload, "preview_id": preview["preview_id"], "idempotency_key": str(uuid4())}, short_task=True)
    return {"operation_id": operation_id, "task": "IMP-" + operation_id.replace("-", "")[:8].upper()}


def assignments(service, _runtime, request, body):
    fields(body, ("master_ids",), ("preview",))
    if "preview" in body and type(body["preview"]) is not bool:
        raise StorageError("INVALID_REQUEST")
    preview_only = body.get("preview", False)
    with service.db.session(transaction="read" if preview_only else "write") as session:
        return catalog.assign_masters(session, request.match_info["id"], body["master_ids"], preview=preview_only)


def unlink(service, _runtime, request, _body):
    with service.db.session(transaction="write") as session:
        return catalog.unlink_master(session, request.match_info["id"], request.match_info["master_id"])


def inspect_folder(service, _runtime, request, body):
    fields(body, ("path",))
    names = service.imports.inspect_folder(body["path"])
    if "limit" not in request.query:
        return {"names": names}
    return folder_page(names, request)


def folder_page(names, request):
    limit = page_limit(request.query)
    after = request.query.get("after")
    if after is not None and after not in names:
        raise StorageError("REVISION_CONFLICT")
    start = names.index(after) + 1 if after is not None else 0
    items = names[start:start + limit]
    return {"items": items, "total": len(names), "next": items[-1] if start + limit < len(names) else None}


def collection_files(service, _runtime, request, _body):
    with service.db.session(transaction="read") as session:
        group = catalog.require(session, SubframeCollection, request.match_info["id"])
        if key := request.match_info.get("file_id"):
            member = catalog.require(session, Subframe, key)
            if member.collection_id != group.id:
                raise StorageError("LIBRARY_RECORD_NOT_FOUND")
            return catalog.collection_members(session, group.id, member_id=member.id)[0]
        limit = page_limit(request.query, default=50)
        membership = Subframe.collection_id == group.id
        total = session.scalar(select(func.count()).select_from(Subframe).where(membership))
        after_key = None
        if after := request.query.get("after"):
            cursor = session.get(Subframe, identifier(after))
            if cursor is None or cursor.collection_id != group.id:
                raise StorageError("REVISION_CONFLICT")
            after_key = (cursor.frame_index, cursor.id)
        members = catalog.collection_members(session, group.id, after=after_key, limit=limit + 1)
        items = members[:limit]
        if items and request.query.get("view") == "assets":
            ids = ",".join(item["id"] for item in items)
            assets = service.library._search_assets(session, {"asset_ids": ids, "sort": "import_index"})
            by_id = {item["id"]: item for item in assets["items"]}
            items = [by_id[item["id"]] for item in items]
        return {"items": items, "total": total, "collection_name": group.name,
                "next": members[limit - 1]["id"] if len(members) > limit else None}


def remove_file(service, _runtime, request, body):
    fields(body, (), ("revision", "impact_revision"))
    return managed_delete.remove_file(service, *deletion_request(request), body)


def add_references(service, _runtime, request, body):
    fields(body, ("parent_path", "assets"))
    with service.db.session(transaction="write") as session:
        return projects.add_references(session, request.match_info["id"], body["parent_path"], body["assets"])


def linked_masters(service, _runtime, request, _body):
    with service.db.session(transaction="read") as session:
        group = catalog.require(session, SubframeCollection, request.match_info["id"])
        query = select(CalibrationMaster).join(CalibrationBinding, CalibrationBinding.master_id == CalibrationMaster.id)
        rows = session.scalars(query.where(CalibrationBinding.collection_id == group.id).order_by(CalibrationMaster.id))
        return {"items": [catalog.view(service, session, "calibration_master", row) for row in rows]}


def project_route(service, _runtime, request, body):
    method = request.method
    with service.db.session(transaction="read" if method == "GET" else "write") as session:
        key = request.match_info.get("id")
        if method == "POST":
            fields(body, ("name",), ("notes",))
            return projects.save_project(session, body)
        if not key and method == "GET" and "name" not in request.query:
            rows = session.scalars(select(Project).order_by(Project.id))
            return filtered_page([catalog.data(row, ("name_key",)) for row in rows], request.query)
        project = (catalog.require(session, Project, key) if key else
                   projects.find_project(session, request.query.get("name")))
        if method == "PATCH":
            fields(body, (), ("revision", "name", "notes"))
            return projects.save_project(session, body, project.id)
        if method == "DELETE":
            fields(body)
            return projects.remove(session, project)
        if request.query.get("view") == "summary":
            return {"project": catalog.data(project, ("name_key",))}
        rows = projects.nodes(session, project.id)
        whole_tree = projects.subtree(rows, None)
        if "path" in request.query:
            row = projects.by_path(rows, request.query["path"])
            if request.query.get("view") == "node" and row:
                return {"node": projects.describe(session, row)}
            if request.query.get("view") == "impact":
                descendants = projects.subtree(rows, row.id) if row else whole_tree
                return projects.impact(descendants)
            if row and row.kind != "folder":
                kind, resource = projects.resolve_resource(session, row.kind, row.resource_id)
                return {"node": projects.describe(session, row),
                        "resource": catalog.view(service, session, kind, resource, detail=True)}
            descendants = projects.subtree(rows, row.id) if row else whole_tree
            if request.query.get("view") == "children":
                if request.query.get("sort") not in (None, "name_asc", "name_desc"):
                    raise StorageError("INVALID_REQUEST")
                parent = row.id if row else None
                entries = [projects.describe(session, child) for child in rows if child.parent_id == parent]
                return {"project": catalog.data(project, ("name_key",)), **filtered_page(entries, request.query)}
            if request.query.get("view") == "descendants":
                if request.query.get("sort") not in (None, "name_asc"):
                    raise StorageError("INVALID_REQUEST")
                entries = projects.descendant_entries(session, descendants, row.id if row else None, request.query["path"])
                return {"project": catalog.data(project, ("name_key",)), **page(entries, request.query),
                        "total": len(entries)}
            rows = descendants
        return {"project": catalog.data(project, ("name_key",)),
                "items": [projects.describe(session, row) for row in rows], **projects.impact(rows)}


def project_node(service, _runtime, request, body):
    with service.db.session(transaction="write") as session:
        project = catalog.require(session, Project, request.match_info["id"])
        key = request.match_info.get("node_id")
        if request.method == "DELETE":
            fields(body)
            row = catalog.require(session, ProjectNode, key)
            return projects.remove(session, project, row)
        if key:
            fields(body, (), ("revision", "name", "parent_id", "parent_path"))
        else:
            fields(body, ("kind",), ("name", "parent_id", "parent_path", "resource_id"))
        return projects.save_node(session, project, body, key)


def project_folders(service, _runtime, request, body):
    fields(body, ("paths",))
    with service.db.session(transaction="write") as session:
        project = catalog.require(session, Project, request.match_info["id"])
        return projects.add_folders(session, project, body["paths"])


def catalog_routes():
    return [
        ("GET", "/catalog/projects", project_route, 200),
        ("POST", "/catalog/projects", project_route, 201),
        ("GET", "/catalog/projects/{id}", project_route, 200),
        ("PATCH", "/catalog/projects/{id}", project_route, 200),
        ("DELETE", "/catalog/projects/{id}", project_route, 200),
        ("POST", "/catalog/projects/{id}/folders", project_folders, 201),
        ("POST", "/catalog/source-folder", inspect_folder, 200),
        ("POST", "/catalog/projects/{id}/nodes", project_node, 201),
        ("POST", "/catalog/projects/{id}/references", add_references, 201),
        ("GET", "/catalog/subframe_collection/{id}/files", collection_files, 200),
        ("GET", "/catalog/subframe_collection/{id}/files/{file_id}", collection_files, 200),
        ("GET", "/catalog/subframe_collection/{id}/files/{file_id}/deletion-impact", deletion_impact, 200),
        ("POST", "/catalog/subframe_collection/{id}/files", append_subframes, 202),
        ("DELETE", "/catalog/subframe_collection/{id}/files/{file_id}", remove_file, 200),
        ("PATCH", "/catalog/projects/{id}/nodes/{node_id}", project_node, 200),
        ("DELETE", "/catalog/projects/{id}/nodes/{node_id}", project_node, 200),
        ("POST", "/catalog/subframe_collection/{id}/bindings", assignments, 200),
        ("GET", "/catalog/subframe_collection/{id}/bindings", linked_masters, 200),
        ("DELETE", "/catalog/subframe_collection/{id}/bindings/{master_id}", unlink, 200),
        ("DELETE", "/catalog/subframe_collection/{id}", remove_collection, 200),
        ("GET", "/catalog/{resource}/{id}/deletion-impact", deletion_impact, 200),
        ("GET", "/catalog/{resource}", listing, 200),
        ("GET", "/catalog/{resource}/{id}", detail, 200),
        ("PATCH", "/catalog/{resource}/{id}", edit, 200),
        ("DELETE", "/catalog/{resource}/{id}", remove_file, 200),
    ]
