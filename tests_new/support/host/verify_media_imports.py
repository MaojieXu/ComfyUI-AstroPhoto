"""Opt-in real ComfyUI verification for image import formats and storage."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import struct
import time
from pathlib import Path
from uuid import uuid4

import httpx
import imagecodecs
import numpy as np
import tifffile
from astropy.io import fits
from tests_new.support.host.environment import E2E, PROJECT, prepare
from tests_new.support.host.verify_isolation import LOCAL, PREFIX, database, endpoint, host, owner, target
from tests_new.support.image_samples import write_dng, write_palette_alpha_tiff, write_partial_apng, write_png16


def _samples(work: Path, run_id: str) -> list[dict[str, object]]:
    work.mkdir(parents=True, exist_ok=True)
    samples: list[dict[str, object]] = []

    def add(
        slug: str,
        filename: str,
        pixels: np.ndarray,
        source_format: str,
        channels: int,
        bit_depth: int,
        sample_type: str,
        source_bit_depth: int,
        *,
        forbidden: tuple[str, ...] = (),
        warnings: tuple[str, ...] = (),
    ) -> None:
        path = work / filename
        samples.append(
            {
                "slug": slug,
                "asset_name": f"ImportQA-{run_id}-{slug}",
                "path": path,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "pixels": pixels,
                "source_format": source_format,
                "channels": channels,
                "bit_depth": bit_depth,
                "sample_type": sample_type,
                "source_bit_depth": source_bit_depth,
                "forbidden": forbidden,
                "warnings": warnings,
            }
        )

    path = work / "fits-scaled.fit"
    raw = np.array([-32768, -2, -1, 0, 1, 42, 32767], dtype=np.int16).reshape(1, 7)
    hdu = fits.PrimaryHDU(raw)
    hdu.header["BSCALE"] = 0.5
    hdu.header["BZERO"] = 100.0
    hdu.header["BLANK"] = 0
    hdu.writeto(path)
    add("fits-scaled", path.name, raw, "fits", 1, 16, "int16", 16, forbidden=("BSCALE", "BZERO", "BLANK"))

    path = work / "fits-unsigned.fit"
    raw = np.array([[0, 1, 32768, 65535]], dtype=np.uint16)
    hdu = fits.PrimaryHDU(raw)
    hdu.header["BLANK"] = 0
    hdu.writeto(path)
    add("fits-unsigned", path.name, raw, "fits", 1, 16, "uint16", 16, forbidden=("BLANK",))

    path = work / "tiff-float16.tif"
    values = np.array(
        [0.0, -0.0, np.finfo(np.float16).smallest_subnormal, 1.5, 65504.0, np.inf, -np.inf, np.nan],
        dtype=np.float16,
    ).reshape(2, 4)
    tifffile.imwrite(path, values, photometric="minisblack")
    add("tiff-float16", path.name, values.astype(np.float32), "tiff", 1, 32, "float32", 16)

    path = work / "tiff-palette-rgb.tif"
    indices = np.array([[0, 1], [2, 3]], dtype=np.uint8)
    colormap = np.zeros((3, 256), dtype=np.uint16)
    for index, value in enumerate((0x1234, 0x1235, 0x1236, 0x1237)):
        colormap[:, index] = [value, value + 0x100, value + 0x200]
    tifffile.imwrite(path, indices, photometric="palette", colormap=colormap)
    add("tiff-palette-rgb", path.name, colormap[:, indices], "tiff", 3, 16, "uint16", 8)

    path = work / "tiff-palette-rgba.tif"
    indices, alpha = write_palette_alpha_tiff(path, colormap)
    rgba_planes = np.concatenate((colormap[:, indices], alpha.astype(np.uint16)[None, ...]))
    add("tiff-palette-rgba", path.name, rgba_planes, "tiff", 4, 16, "uint16", 8)

    rgb = np.array([[[0x1234, 0x2345, 0x3456], [0x1235, 0x2346, 0x3457]]], dtype=np.uint16)
    path = work / "png16-rgb.png"
    write_png16(path, 2, rgb)
    add("png16-rgb", path.name, np.moveaxis(rgb, -1, 0), "png", 3, 16, "uint16", 16)

    la = np.array([[[0x1234, 0x8000], [0x1235, 0x8001]]], dtype=np.uint16)
    path = work / "png16-la.png"
    write_png16(path, 4, la)
    add("png16-la", path.name, np.moveaxis(la, -1, 0), "png", 2, 16, "uint16", 16)

    rgba = np.array([[[0x1234, 0x2345, 0x3456, 0x1000], [0x1235, 0x2346, 0x3457, 0x2000]]], dtype=np.uint16)
    path = work / "png16-rgba.png"
    write_png16(path, 6, rgba)
    add("png16-rgba", path.name, np.moveaxis(rgba, -1, 0), "png", 4, 16, "uint16", 16)

    path = work / "png16-rgb-trns.png"
    write_png16(path, 2, rgb, struct.pack(">HHH", 0x1234, 0x2345, 0x3456))
    alpha = np.array([[[0, 65535]]], dtype=np.uint16)
    add("png16-rgb-trns", path.name, np.concatenate((np.moveaxis(rgb, -1, 0), alpha), axis=0), "png", 4, 16, "uint16", 16)

    frames = np.array(
        [
            [[[0x1234, 0x2345, 0x3456], [0x1235, 0x2346, 0x3457]]],
            [[[0x1236, 0x2347, 0x3458], [0x1237, 0x2348, 0x3459]]],
        ],
        dtype=np.uint16,
    )
    path = work / "png16-apng.png"
    path.write_bytes(imagecodecs.apng_encode(frames, delay=100))
    add("png16-apng", path.name, np.moveaxis(frames[0], -1, 0), "png", 3, 16, "uint16", 16, warnings=("first_frame_only",))

    path = work / "png16-partial.png"
    write_partial_apng(path)
    partial = np.array([[[0, 0, 0, 0], [1, 257, 65535, 65535]]], dtype=np.uint16)
    add("png16-partial", path.name, np.moveaxis(partial, -1, 0), "png", 4, 16, "uint16", 16, warnings=("first_frame_only",))

    path = work / "synthetic.dng"
    add("dng", path.name, write_dng(path), "dng", 1, 16, "uint16", 16)
    return samples


async def _json(http: httpx.AsyncClient, method: str, url: str, expected: set[int], **kwargs) -> dict:
    response = await http.request(method, url, **kwargs)
    if response.status_code not in expected:
        raise AssertionError(f"{method} {url}: {response.status_code} {response.text[:1000]}")
    return response.json() if response.content else {}


async def _wait_import(http: httpx.AsyncClient, base: str, operation_id: int) -> dict:
    deadline = time.monotonic() + 120
    while True:
        receipt = await _json(http, "GET", f"{base}/asset-imports/{operation_id}?limit=10", {200})
        if receipt["status"] not in ("queued", "running"):
            return receipt
        if time.monotonic() > deadline:
            raise TimeoutError(f"import operation {operation_id} did not finish")
        await asyncio.sleep(0.05)


async def _wait_operation(http: httpx.AsyncClient, base: str, operation_id: int) -> dict:
    deadline = time.monotonic() + 120
    while True:
        detail = await _json(http, "GET", f"{base}/storage/operations/{operation_id}", {200})
        if detail["status"] not in ("queued", "running"):
            return detail
        if time.monotonic() > deadline:
            raise TimeoutError(f"storage operation {operation_id} did not finish")
        await asyncio.sleep(0.05)


async def _verify_capabilities(http: httpx.AsyncClient, base: str, headers: dict[str, str]) -> list[str]:
    data = await _json(http, "GET", f"{base}/media/capabilities", {200}, headers=headers)
    items = {(item["source_format"], item["media_type"]): item for item in data["items"]}
    for name in ("heic", "heif", "avif"):
        assert items[(name, "image")]["import"] == "unsupported", items[(name, "image")]
    expanded = ("3fr", "ari", "erf", "kdc", "mrw", "x3f", "raw")
    for name in expanded:
        assert items[(name, "image")]["import"] == "conditional", items[(name, "image")]
    return list(expanded)


async def _delete_asset(http: httpx.AsyncClient, base: str, headers: dict[str, str], data: dict, entry: dict) -> None:
    asset_id = int(entry["asset_id"])
    impact = await _json(http, "GET", f"{base}/assets/{asset_id}/deletion-impact", {200}, headers=headers)
    assert impact["allowed"], impact
    receipt = await _json(
        http,
        "DELETE",
        f"{base}/assets/{asset_id}",
        {200},
        headers=headers,
        json={
            "expected_version": impact["row_version"],
            "confirmation": impact["confirmation"],
            "idempotency_key": f"qa-delete-{entry['asset_name']}",
        },
    )
    detail = await _wait_operation(http, base, int(receipt["operation_id"]))
    assert detail["status"] == "completed" and detail["cleanup_pending"] is False, detail
    assert (detail.get("result") or {}).get("deleted") is True, detail
    directory = Path(data["root"]) / "storage" / "images" / entry["asset_name"]
    if directory.exists():
        raise AssertionError(f"asset directory remains after delete: {directory}")


async def _verify_isolated(run: Path, data: dict, report: dict) -> None:
    base, headers = endpoint(data), {**target(data), "Sec-Fetch-Site": "same-origin"}
    created: list[dict] = []
    error: BaseException | None = None
    async with httpx.AsyncClient(trust_env=False, timeout=60, headers=headers) as http:
        try:
            status = await _json(http, "GET", f"{base}/status", {200}, headers=headers)
            assert status["status"] == "ready" and status["mcp"]["status"] == "running"
            assert status["runtime_id"] == data["runtime"] and status["storage"]["instance_id"] == data["instance"]
            assert status["capabilities"]["asset_import"]["available"] and status["capabilities"]["tasks"]["available"]
            report["formats"] = await _verify_capabilities(http, base, headers)
            results = []
            samples = _samples(run / "sources", run.name)
            for sample in samples:
                path = sample["path"]
                asset_name = str(sample["asset_name"])
                preview = await _json(
                    http,
                    "POST",
                    f"{base}/asset-imports/preview",
                    {200},
                    headers=headers,
                    json={"media_type": "image", "name": asset_name, "source": {"kind": "host_paths", "paths": [str(path)]}},
                )
                item = preview["items"][0] if preview.get("items") else {}
                assert preview["state"] == "ready" and preview["allowed"] is True, preview
                assert item["source_format"] == sample["source_format"], item
                assert item["source_bit_depth"] == sample["source_bit_depth"], item
                assert tuple(item["warnings"]) == sample["warnings"], item
                assert item["action"] == "to_fits", item
                accepted = await _json(
                    http,
                    "POST",
                    f"{base}/asset-imports",
                    {202},
                    headers=headers,
                    json={"preview_id": preview["preview_id"], "idempotency_key": f"qa-{run.name}-{sample['slug']}"},
                )
                receipt = await _wait_import(http, base, int(accepted["operation_id"]))
                assert receipt["status"] == "completed", receipt
                assert receipt["created_count"] == 1 and receipt["failed_count"] == 0, receipt
                asset_id = int(receipt["created"][0]["asset_id"])
                created.append({"asset_id": asset_id, "asset_name": asset_name})
                detail = await _json(http, "GET", f"{base}/assets/{asset_id}", {200}, headers=headers)
                assert detail["name"] == asset_name and detail["media_type"] == "image", detail
                files = await _json(
                    http,
                    "GET",
                    f"{base}/assets/{asset_id}/files?expected_version={detail['row_version']}",
                    {200},
                    headers=headers,
                )
                assert files["total"] == 1 and len(files["items"]) == 1, files
                stored = files["items"][0]
                metadata = stored["media_properties"]
                conversion = stored["conversion"]
                assert stored["file_format"] == "fits", stored
                assert conversion["source_format"] == sample["source_format"], conversion
                assert conversion["conversion_method"] == "to_fits", conversion
                assert metadata["channels"] == sample["channels"], metadata
                assert metadata["bit_depth"] == sample["bit_depth"], metadata
                assert metadata["sample_type"] == sample["sample_type"], metadata
                output = Path(data["root"]) / "storage" / "images" / asset_name / stored["stored_filename"]
                assert output.is_file(), output
                assert output.stat().st_size == item["estimated_output_bytes"] == stored["size_bytes"]
                assert hashlib.sha256(path.read_bytes()).hexdigest() == sample["sha256"]
                with fits.open(output, memmap=False) as hdus:
                    assert len(hdus) == 1 and "COMMENT" not in hdus[0].header
                    assert not set(sample["forbidden"]) & set(hdus[0].header)
                    np.testing.assert_array_equal(hdus[0].data, sample["pixels"])
                results.append(
                    {
                        "slug": sample["slug"],
                        "bytes": output.stat().st_size,
                        "channels": metadata["channels"],
                        "bit_depth": metadata["bit_depth"],
                        "sample_type": metadata["sample_type"],
                    }
                )

            fake_raw = run / "sources" / "fake.x3f"
            fake_raw.write_bytes(b"not a decodable raw")
            raw_plan = await _json(
                http,
                "POST",
                f"{base}/asset-imports/preview",
                {200},
                headers=headers,
                json={"media_type": "image", "source": {"kind": "host_paths", "paths": [str(fake_raw)]}},
            )
            assert raw_plan["allowed"] is False and "raw_not_supported" in raw_plan["items"][0]["blockers"], raw_plan
            await _json(http, "DELETE", f"{base}/asset-imports/preview/{raw_plan['preview_id']}", {204}, headers=headers)
            fake_heic = run / "sources" / "fake.heic"
            fake_heic.write_bytes(b"not a supported heic")
            heic_plan = await _json(
                http,
                "POST",
                f"{base}/asset-imports/preview",
                {200},
                headers=headers,
                json={"media_type": "image", "source": {"kind": "host_paths", "paths": [str(fake_heic)]}},
            )
            assert heic_plan["allowed"] is False and "heif_decoder_not_installed" in heic_plan["items"][0]["blockers"], heic_plan
            await _json(http, "DELETE", f"{base}/asset-imports/preview/{heic_plan['preview_id']}", {204}, headers=headers)
            report.update(
                validated=results,
                negative={"x3f": "raw_not_supported", "heic": "heif_decoder_not_installed"},
            )
        except BaseException as exc:
            error = exc
        finally:
            cleanup_errors = []
            for entry in reversed(created):
                try:
                    await _delete_asset(http, base, headers, data, entry)
                except Exception as exc:
                    cleanup_errors.append(f"{entry['asset_name']}: {exc}")
            if cleanup_errors:
                raise RuntimeError("cleanup failed: " + "; ".join(cleanup_errors)) from error
        if error is not None:
            raise error
        for sample in samples:
            assert hashlib.sha256(sample["path"].read_bytes()).hexdigest() == sample["sha256"], sample["slug"]
        report["cleanup"] = "all test assets deleted, sources unchanged"


async def _verify_production(http: httpx.AsyncClient, report: dict) -> None:
    ports = (8188, 8765)
    pid = owner(ports)
    identity = database(PROJECT / ".artifact/dev-home/.astrophoto", formal=True)
    base = f"http://127.0.0.1:8188{PREFIX}"
    status = (await http.get(base + "/status", headers=LOCAL)).raise_for_status().json()
    assert status["status"] == "ready" and status["mcp"]["status"] == "running"
    assert status["storage"] == {"status": "ready", "instance_id": identity}
    headers = {
        **LOCAL,
        "Sec-Fetch-Site": "same-origin",
        "X-AstroPhoto-Runtime-ID": status["runtime_id"],
        "X-AstroPhoto-Instance-ID": identity,
    }
    details = (await http.get(base + "/mcp", headers=headers)).raise_for_status().json()
    assert details["url"] == "http://127.0.0.1:8765/mcp"
    assert status["capabilities"]["asset_import"]["available"] and status["capabilities"]["tasks"]["available"]
    report.update(
        pid=pid,
        runtime=status["runtime_id"],
        instance=identity,
        formats=await _verify_capabilities(http, base, headers),
        writes="disabled in production mode",
    )
    assert owner(ports) == pid


async def verify(run: Path, mode: str, report: dict) -> None:
    if mode == "production":
        async with httpx.AsyncClient(trust_env=False, timeout=30) as http:
            await _verify_production(http, report)
        return
    prepared = prepare(run, "media-imports")
    with host(run, "media-imports", prepared, report) as data:
        await _verify_isolated(run, data, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("isolated", "production"))
    mode = parser.parse_args().mode
    if not __debug__:
        raise RuntimeError("Acceptance requires assertions")
    run = E2E / f"media-imports-{mode}-{uuid4().hex[:10]}"
    run.mkdir(parents=True)
    print(run, flush=True)
    report = {"passed": False}
    try:
        asyncio.run(verify(run, mode, report))
        report["passed"] = True
    finally:
        (run / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(report)
