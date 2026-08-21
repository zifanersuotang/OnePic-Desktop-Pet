"""
本模块验证声明式配方、动作语义隔离、视觉质量契约、发布运行默认值、隐私模式与
ZIP 完整性。

测试只在项目测试沙箱生成占位文件，不读取真实 user_assets、不运行 PyInstaller，
也不访问网络。
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw
import pytest

from onepic_desktop_pet.recipe import RecipeError, load_recipe, validate_recipe
from tools import build_pet_workspace, release_pet


def test_privacy_scan_exempts_vendor_source_folder_but_not_user_assets(
    tmp_path: Path,
) -> None:
    vendor = (
        tmp_path
        / "_internal"
        / "PySide6"
        / "qml"
        / "designer"
        / "source"
        / "template.qml"
    )
    vendor.parent.mkdir(parents=True)
    vendor.write_text("Item {}", encoding="utf-8")

    passed = release_pet.privacy_scan(tmp_path)

    assert passed["status"] == "passed"

    private = tmp_path / "user_assets" / "pets" / "source" / "original.png"
    private.parent.mkdir(parents=True)
    private.write_bytes(b"private")

    failed = release_pet.privacy_scan(tmp_path)

    assert failed["status"] == "failed"
    assert any("禁止的私密目录名" in item for item in failed["failures"])


def test_privacy_scan_rejects_companion_database_and_dpapi_ciphertext(
    tmp_path: Path,
) -> None:
    """陪伴历史和密钥密文即使被误复制也不得进入发布包。"""

    (tmp_path / "companion.sqlite3").write_bytes(b"SQLite format 3\x00")
    (tmp_path / "companion-api-key.dpapi").write_bytes(b"ciphertext")

    result = release_pet.privacy_scan(tmp_path)

    assert result["status"] == "failed"
    assert len(result["failures"]) == 3


def test_privacy_scan_rejects_any_windows_absolute_path_and_disguised_data(
    tmp_path: Path,
) -> None:
    """非 Users/Documents 盘符路径与改后缀私密数据也必须失败。"""

    (tmp_path / "paths.json").write_text(
        json.dumps(
            {
                "first": r"D:\Private\client\profile.json",
                "second": r"C:\Temp\onepic\memory.db",
                "safe_url": "https://example.test/v1",
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "renamed-cache.bin").write_bytes(
        b"SQLite format 3\x00" + b"\x00" * 32
    )
    (tmp_path / "renamed-secret.bin").write_bytes(
        b"ONEPIC-DPAPI\x01" + b"ciphertext"
    )

    result = release_pet.privacy_scan(tmp_path)

    assert result["status"] == "failed"
    assert any("本机绝对路径" in failure for failure in result["failures"])
    assert any("SQLite 数据库文件头" in failure for failure in result["failures"])
    assert any("DPAPI 密文文件头" in failure for failure in result["failures"])


def test_release_settings_require_disabled_empty_movement_region(
    tmp_path: Path,
) -> None:
    """分享构建必须提供区域入口，但禁止预置制作者开关和屏幕坐标。"""

    settings = tmp_path / "settings.json"
    settings.write_text(
        json.dumps(
            {
                "movement_region_enabled": False,
                "movement_region": None,
            }
        ),
        encoding="utf-8",
    )
    assert release_pet.validate_release_settings(settings)["status"] == "passed"

    settings.write_text(
        json.dumps(
            {
                "movement_region_enabled": True,
                "movement_region": [100, 100, 800, 500],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="默认开关"):
        release_pet.validate_release_settings(settings)

    settings.write_text(
        json.dumps(
            {
                "movement_region_enabled": False,
                "movement_region": [100, 100, 800, 500],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="活动区域坐标"):
        release_pet.validate_release_settings(settings)


def _approved_workflow(pet_id: str) -> dict[str, object]:
    """返回与素材哈希绑定的最小测试审批状态。"""

    return {
        "version": 2,
        "pet_id": pet_id,
        "character": {
            "status": "approved",
            "user_confirmed": True,
            "candidate_sha256": "a" * 64,
            "approved_candidate_sha256": "a" * 64,
        },
        "walk": {
            "status": "approved",
            "user_confirmed": True,
            "asset_sha256": "b" * 64,
            "approved_asset_sha256": "b" * 64,
        },
    }


def _release_workspace(root: Path, pet_id: str) -> Path:
    """创建最小的已 QA 工作区。"""

    workspace = root / pet_id
    (workspace / "runtime").mkdir(parents=True)
    (workspace / "review").mkdir()
    (workspace / "source").mkdir()
    config = {
        "schema_version": 2,
        "pet_id": pet_id,
        "display_name": "测试宠物",
        "canvas_size": [560, 500],
        "character_file": "candidate/approved.png",
        "selfie_file": "source/selfie.png",
        "actions_directory": "actions/transparent",
        "walk_directory": "walk/frames",
        "runtime_directory": "runtime",
        "review_directory": "review",
    }
    (workspace / "pet-config.json").write_text(
        json.dumps(config, ensure_ascii=False),
        encoding="utf-8",
    )
    (workspace / "workflow.json").write_text(
        json.dumps(_approved_workflow(pet_id)),
        encoding="utf-8",
    )
    (workspace / "runtime" / "manifest.json").write_text(
        json.dumps(
            {
                "pet_id": pet_id,
                "animations": {},
                "base_frame_count": 38,
                "optional_touch_frame_count": 0,
                "total_frame_count": 38,
            }
        ),
        encoding="utf-8",
    )
    (workspace / "runtime" / "frame.png").write_bytes(b"runtime")
    (workspace / "review" / "assets-qa.json").write_text(
        json.dumps(
            {
                "status": "passed",
                "base_frame_count": 38,
                "optional_touch_frame_count": 0,
                "extension_frame_count": 33,
                "directional_frame_count": 0,
                "total_frame_count": 38,
                "total_asset_frame_count": 71,
            }
        ),
        encoding="utf-8",
    )
    Image.new("RGB", (32, 32), "orange").save(
        workspace / "source" / "selfie.png"
    )
    return workspace


def test_recipe_declares_38_base_plus_two_optional_touch_slots() -> None:
    """默认配方应固定 38 帧基础，并为新宠物默认声明两张过渡帧。"""

    recipe = load_recipe()
    assert recipe["base_frame_count"] == 38
    assert sum(item["count"] for item in recipe["animations"].values()) == 38
    touch = recipe["touch_feedback"]
    assert touch["maximum_optional_frames"] == 2
    assert touch["default_for_new_pets"] == 2
    assert touch["recommended_for_new_pets"] == 2
    assert recipe["animations"]["curious"]["reuse"] == "happy"
    assert recipe["animations"]["curious"]["frames"][0]["source"] == "happy"


def test_recipe_rejects_changed_base_count() -> None:
    recipe = load_recipe()
    changed = json.loads(json.dumps(recipe))
    changed["animations"]["idle"]["count"] = 5
    with pytest.raises(RecipeError, match="frames 数量"):
        validate_recipe(changed)


def test_alpha_mass_contract_reports_exact_failing_frame(tmp_path: Path) -> None:
    """超阈值时 QA 必须指出具体帧、偏差和阈值。"""

    runtime = tmp_path / "runtime"
    frame = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    ImageDraw.Draw(frame).rectangle((20, 20, 79, 79), fill="black")
    (runtime / "idle").mkdir(parents=True)
    frame.save(runtime / "idle" / "idle_01.png")
    report = build_pet_workspace.build_quality_report(
        {"animations": {"idle": ["idle/idle_01.png"]}},
        runtime,
        canvas_size=(100, 100),
        expected_masses={"idle/idle_01.png": 10_000.0},
        visual_mass={"static_tolerance_ratio": 0.1},
    )
    assert report["status"] == "failed"
    assert any(
        "idle/idle_01.png" in failure and "alpha mass 偏差" in failure
        for failure in report["failures"]
    )


def test_walk_qa_rejects_translation_only_cycle() -> None:
    """八张完全相同轮廓仅整体平移时必须失败。"""

    frames = []
    for offset in range(8):
        image = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
        ImageDraw.Draw(image).rectangle(
            (40 + offset, 20, 70 + offset, 100),
            fill="black",
        )
        frames.append(image)
    report = build_pet_workspace.build_walk_quality_report(frames, {})
    assert report["status"] == "failed"
    assert any("整体平移" in failure for failure in report["failures"])


def test_prepare_share_no_selfie_excludes_private_photo(
    tmp_path: Path,
    monkeypatch,
) -> None:
    workspace = _release_workspace(tmp_path / "pets", "safe-pet")
    monkeypatch.setattr(release_pet, "workspace_path", lambda _pet_id: workspace)
    output = tmp_path / "package"

    report = release_pet.prepare_package("safe-pet", "share-no-selfie", output)

    assert not (output / "user_assets" / "selfie.png").exists()
    assert report["selfie_included"] is False
    assert report["base_frame_count"] == 38
    assert report["optional_touch_frame_count"] == 0
    assert report["extension_frame_count"] == 33
    assert report["directional_frame_count"] == 0
    assert report["total_frame_count"] == 38
    assert report["total_asset_frame_count"] == 71
    assert report["privacy_scan"]["status"] == "passed"
    assert not any(
        part in {"source", "candidate", "backups"}
        for path in report["privacy_scan"]["files"]
        for part in Path(path).parts
    )


def test_share_selfie_requires_hash_approval(
    tmp_path: Path,
    monkeypatch,
) -> None:
    workspace = _release_workspace(tmp_path / "pets", "approval-pet")
    monkeypatch.setattr(release_pet, "workspace_path", lambda _pet_id: workspace)
    with pytest.raises(RuntimeError, match="selfie_approved_sha256"):
        release_pet.prepare_package(
            "approval-pet",
            "share-with-approved-selfie",
            tmp_path / "package",
        )


def test_finalize_release_verifies_complete_directory_zip(
    tmp_path: Path,
) -> None:
    distribution = tmp_path / "OnePicDesktopPet"
    distribution.mkdir()
    (distribution / "OnePicDesktopPet.exe").write_bytes(b"MZ-test")
    (distribution / "_internal").mkdir()
    (distribution / "_internal" / "runtime.bin").write_bytes(b"runtime")
    packaged_config = distribution / "_internal" / "config"
    packaged_config.mkdir()
    (packaged_config / "settings.json").write_text(
        json.dumps(
            {
                "movement_region_enabled": False,
                "movement_region": None,
            }
        ),
        encoding="utf-8",
    )

    result = release_pet.finalize_release(
        "zip-pet",
        "share-no-selfie",
        distribution,
        tmp_path / "release",
        tests_passed=True,
        source_smoke_passed=True,
        packaged_smoke_passed=True,
        hybrid_pet_window_smoke_passed=True,
    )

    details = result["details"]
    assert details["zip_crc"] == "passed"
    assert set(details["verification"].values()) >= {
        "passed",
        "isolated ONEPIC_SETTINGS_DIR",
        "isolated ONEPIC_COMPANION_DATA_DIR",
    }
    assert details["verification"]["hybrid_pet_window_smoke"] == "passed"
    assert details["release_settings"]["status"] == "passed"
    assert len(details["archive_sha256"]) == 64
    with zipfile.ZipFile(result["archive"]) as archive:
        assert archive.testzip() is None
        assert "OnePicDesktopPet/OnePicDesktopPet.exe" in archive.namelist()


def test_release_smoke_isolates_and_restores_companion_data_directory() -> None:
    """源码与成品烟测都不得读取或改写用户真实陪伴数据库。"""

    script = (
        release_pet.PROJECT_ROOT / "scripts" / "release_pet.ps1"
    ).read_text(encoding="utf-8-sig")

    assert "$savedCompanionDataRoot = $env:ONEPIC_COMPANION_DATA_DIR" in script
    assert "$smokeCompanionData" in script
    assert "$packagedCompanionData" in script
    assert script.count("$env:ONEPIC_COMPANION_DATA_DIR =") >= 3
    assert "Remove-Item Env:ONEPIC_COMPANION_DATA_DIR" in script
    assert "finally {" in script


def test_release_runs_part56_dom_alignment_gate_for_bound_accessories() -> None:
    """声明 Cubism Part 绑定后，发布必须重跑最终 DOM 鼻位门禁。"""

    script = (
        release_pet.PROJECT_ROOT / "scripts" / "release_pet.ps1"
    ).read_text(encoding="utf-8-sig")

    assert "accessory_qa_preset_file" in script
    assert "capture_live2d_presets.py" in script
    assert "--runtime-manifest $activeManifest" in script
    assert "maximum_nose_alignment_error_css_px" in script
    assert "-gt 1.0" in script
