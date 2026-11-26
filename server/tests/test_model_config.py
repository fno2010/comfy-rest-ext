"""Tests for the optional models.json config and per-model assets."""

from __future__ import annotations

import json

import pytest

import api.catalog as catalog
from api.tasks.video_task import GenerationTask
from api.workflows.anima import build_anima_task


@pytest.fixture(autouse=True)
def restore_catalog():
    specs = dict(catalog._SPECS)
    aliases = dict(catalog._ALIASES)
    builders = dict(catalog.BUILDERS)
    modalities = dict(catalog.BUILDER_MODALITY)
    tasks = dict(catalog.BUILDER_TASKS)
    default_keys = dict(catalog.BUILDER_DEFAULTS_KEYS)
    asset_keys = dict(catalog.BUILDER_ASSET_KEYS)
    yield
    catalog._SPECS.clear()
    catalog._SPECS.update(specs)
    catalog._ALIASES.clear()
    catalog._ALIASES.update(aliases)
    catalog.BUILDERS.clear()
    catalog.BUILDERS.update(builders)
    catalog.BUILDER_MODALITY.clear()
    catalog.BUILDER_MODALITY.update(modalities)
    catalog.BUILDER_TASKS.clear()
    catalog.BUILDER_TASKS.update(tasks)
    catalog.BUILDER_DEFAULTS_KEYS.clear()
    catalog.BUILDER_DEFAULTS_KEYS.update(default_keys)
    catalog.BUILDER_ASSET_KEYS.clear()
    catalog.BUILDER_ASSET_KEYS.update(asset_keys)


def _write(tmp_path, models):
    path = tmp_path / "models.json"
    path.write_text(json.dumps({"models": models}))
    return path


def _image_size(**overrides):
    data = {
        "default_width": 768,
        "default_height": 768,
        "min_width": 512,
        "min_height": 512,
        "max_width": 1536,
        "max_height": 1536,
        "step": 16,
        "max_pixels": 1536 * 1536,
        "default_megapixels": 1.0,
    }
    data.update(overrides)
    return data


def _task(**overrides):
    data = dict(
        task_id="image_cfg",
        status="queued",
        prompt="a cat",
        task_type="t2i",
        width=768,
        height=768,
        length=1,
        seed=1,
        model_id="anima-base",
        modality="image",
    )
    data.update(overrides)
    return GenerationTask(**data)


def test_new_model_from_config(tmp_path):
    path = _write(tmp_path, {
        "my-anima": {
            "builder": "anima",
            "modality": "image",
            "tasks": ["t2i"],
            "aliases": ["my-anima-alt"],
            "alias_tasks": {"my-anima-alt": "t2i"},
            "defaults": {"steps": 12, "cfg": 2.0},
            "capabilities": ["negative_prompt", "n"],
            "assets": {
                "unet": "custom-anima.safetensors",
                "text_encoder": "custom-te.safetensors",
                "vae": "custom-vae.safetensors",
            },
            "size": _image_size(),
            "max_n": 2,
            "timeout_s": 600,
            "description": "custom model",
        }
    })
    loaded = catalog.load_model_config(path)
    assert loaded == ("my-anima",)
    spec = catalog.get_model("my-anima-alt")
    assert spec.id == "my-anima"
    assert spec.family == "anima"
    assert spec.defaults["steps"] == 12
    assert spec.defaults["cfg"] == 2.0
    assert spec.assets["unet"] == "custom-anima.safetensors"
    assert spec.max_n == 2
    assert spec.timeout_s == 600
    assert catalog.alias_task_type("my-anima-alt") == "t2i"


def test_override_existing_model_inherits_unspecified_fields(tmp_path):
    path = _write(tmp_path, {
        "anima-base": {
            "assets": {"unet": "override.safetensors"},
            "defaults": {"steps": 5},
            "aliases": ["anima-custom"],
        }
    })
    catalog.load_model_config(path)
    spec = catalog.get_model("anima-custom")
    assert spec.id == "anima-base"
    assert spec.modality == "image"
    assert spec.family == "anima"
    assert spec.tasks == ("t2i", "img2img")
    assert spec.size is not None
    assert spec.assets["unet"] == "override.safetensors"
    assert spec.defaults["steps"] == 5
    assert spec.defaults["sampler"] == "euler"
    assert spec.capabilities == frozenset({"negative_prompt", "n", "seed", "img2img"})
    assert catalog.get_model("anima-base") is spec


def test_invalid_config_rolls_back(tmp_path):
    path = _write(tmp_path, {
        "broken": {
            "builder": "does-not-exist",
            "modality": "image",
            "tasks": ["t2i"],
        }
    })
    before = catalog.all_model_ids()
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(path)
    assert catalog.all_model_ids() == before


def test_dynamic_builder_module_is_loaded(tmp_path):
    descriptor = "api.workflows.anima:build_anima_task"
    path = _write(tmp_path, {
        "dynamic-anima": _new_image(
            "dynamic-anima",
            builder=descriptor,
            defaults={"steps": 2, "cfg": 3.0},
        ),
    })
    catalog.load_model_config(path)
    spec = catalog.get_model("dynamic-anima")
    assert spec.family == descriptor
    assert spec.build is build_anima_task
    assert descriptor in catalog.BUILDERS
    assert catalog.BUILDER_MODALITY[descriptor] == "image"
    assert catalog.BUILDER_TASKS[descriptor] == frozenset({"t2i"})
    built = spec.build(_task(
        model_id=spec.id,
        variant=spec.variant,
        assets=spec.assets,
        params=spec.defaults,
    ))
    assert built.workflow


def test_dynamic_builder_rolls_back_on_later_error(tmp_path):
    descriptor = "api.workflows.anima:build_anima_task"
    path = _write(tmp_path, {
        "dynamic-anima": _new_image("dynamic-anima", builder=descriptor),
        "broken": _new_image("broken", builder="missing.module:build"),
    })
    before_models = catalog.all_model_ids()
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(path)
    assert descriptor not in catalog.BUILDERS
    assert catalog.all_model_ids() == before_models


def test_dynamic_builder_requires_declared_capabilities(tmp_path):
    path = _write(tmp_path, {
        "dynamic-anima": {
            "builder": "api.workflows.anima:build_anima_task",
            "modality": "image",
            "tasks": [],
            "size": _image_size(),
        },
    })
    with pytest.raises(catalog.ModelConfigError, match="tasks"):
        catalog.load_model_config(path)


def test_acceleration_allowlist_can_be_configured(tmp_path):
    path = _write(tmp_path, {
        "minimax-h3": {"acceleration": ["sage", "easycache"]},
    })
    catalog.load_model_config(path)
    spec = catalog.get_model("minimax-h3")
    assert spec.accel_methods == frozenset({"sage", "easycache"})


def test_invalid_acceleration_allowlist_rejected(tmp_path):
    with pytest.raises(catalog.ModelConfigError, match="acceleration"):
        catalog.load_model_config(_write(tmp_path, {
            "minimax-h3": {"acceleration": 42},
        }))
    with pytest.raises(catalog.ModelConfigError, match="acceleration"):
        catalog.load_model_config(_write(tmp_path, {
            "minimax-h3": {"acceleration": [""]},
        }))


def test_alias_collision_rejected(tmp_path):
    path = _write(tmp_path, {
        "new-model": {
            "builder": "anima",
            "modality": "image",
            "tasks": ["t2i"],
            "aliases": ["anima-base"],
            "size": _image_size(),
        }
    })
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(path)


def test_builder_uses_task_assets():
    built = build_anima_task(_task(assets={
        "unet": "asset-model.safetensors",
        "text_encoder": "asset-te.safetensors",
        "vae": "asset-vae.safetensors",
    }))
    nodes = built.workflow
    unet_id = next(nid for nid, n in nodes.items() if n["class_type"] == "UNETLoader")
    assert nodes[unet_id]["inputs"]["unet_name"] == "asset-model.safetensors"
    vae_id = next(nid for nid, n in nodes.items() if n["class_type"] == "VAELoader")
    assert nodes[vae_id]["inputs"]["vae_name"] == "asset-vae.safetensors"


def test_env_asset_override_wins(monkeypatch):
    monkeypatch.setenv("ANIMA_UNET", "env-model.safetensors")
    built = build_anima_task(_task(assets={"unet": "config-model.safetensors"}))
    nodes = built.workflow
    unet_id = next(nid for nid, n in nodes.items() if n["class_type"] == "UNETLoader")
    assert nodes[unet_id]["inputs"]["unet_name"] == "env-model.safetensors"


def _new_image(model_id, **overrides):
    data = {
        "builder": "anima",
        "modality": "image",
        "tasks": ["t2i"],
        "defaults": {"steps": 1},
        "size": _image_size(),
    }
    data.update(overrides)
    return data


def test_batch_alias_conflict_is_order_independent(tmp_path):
    entries = {
        "cfg-a": _new_image("cfg-a", aliases=["cfg-b"]),
        "cfg-b": _new_image("cfg-b"),
    }
    for order in (["cfg-a", "cfg-b"], ["cfg-b", "cfg-a"]):
        path = _write(tmp_path, {key: entries[key] for key in order})
        with pytest.raises(catalog.ModelConfigError):
            catalog.load_model_config(path)
        assert catalog.get_model("anima-base").id == "anima-base"


def test_alias_reusable_after_override_drops_it(tmp_path):
    path = _write(tmp_path, {
        "minimax-h3": {"aliases": ["minimax-h3-t2v"]},
        "minimax-h3-i2v": {
            "builder": "h3",
            "modality": "video",
            "tasks": ["t2va"],
        },
    })
    catalog.load_model_config(path)
    assert catalog.get_model("minimax-h3-i2v").id == "minimax-h3-i2v"
    with pytest.raises(KeyError):
        catalog.get_model("minimax-h3-r2v")


def test_apply_phase_failure_leaves_registry_untouched(tmp_path):
    path = _write(tmp_path, {
        "temp-a": _new_image("temp-a", aliases=["temp-b"]),
        "temp-b": _new_image("temp-b"),
    })
    before = catalog.all_model_ids()
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(path)
    assert catalog.all_model_ids() == before
    with pytest.raises(KeyError):
        catalog.get_model("temp-a")


def test_empty_model_id_rejected(tmp_path):
    path = _write(tmp_path, {"": _new_image("")})
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(path)


def test_invalid_utf8_is_wrapped(tmp_path):
    path = tmp_path / "models.json"
    path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(path)


def test_size_override_merges_and_validates(tmp_path):
    path = _write(tmp_path, {
        "anima-base": {"size": {"max_width": 2048}},
    })
    catalog.load_model_config(path)
    spec = catalog.get_model("anima-base")
    assert spec.size.max_width == 2048
    assert spec.size.default_width == 1024

    bad = _write(tmp_path, {
        "anima-base": {"size": {"default_width": "768"}},
    })
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(bad)


def test_builder_modality_and_tasks_validated(tmp_path):
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(_write(tmp_path, {
            "bad-video-anima": _new_image("bad-video-anima", modality="video"),
        }))
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(_write(tmp_path, {
            "bad-edit-anima": _new_image("bad-edit-anima", tasks=["edit"]),
        }))
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(_write(tmp_path, {
            "bad-image-h3": {
                "builder": "h3",
                "modality": "image",
                "tasks": ["t2va"],
                "size": _image_size(),
            },
        }))


def test_new_image_model_requires_steps(tmp_path):
    entry = _new_image("no-steps")
    entry.pop("defaults")
    path = _write(tmp_path, {"no-steps": entry})
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(path)


TURBO_ASSETS = {
    "unet": "base.safetensors",
    "turbo_unet": "turbo.safetensors",
    "text_encoder": "te.safetensors",
    "vae": "vae.safetensors",
    "turbo_lora": "turbo-lora.safetensors",
}


def _unet_name(built):
    nodes = built.workflow
    unet_id = next(nid for nid, n in nodes.items() if n["class_type"] == "UNETLoader")
    return nodes[unet_id]["inputs"]["unet_name"]


def test_turbo_variant_uses_turbo_assets(tmp_path):
    """Explicit variant drives turbo assets even without a -turbo id."""
    path = _write(tmp_path, {
        "my-anima-fast": _new_image(
            "my-anima-fast",
            variant="turbo",
            defaults={"steps": 8},
            assets=TURBO_ASSETS,
        ),
    })
    catalog.load_model_config(path)
    spec = catalog.get_model("my-anima-fast")
    built = build_anima_task(_task(
        model_id="my-anima-fast",
        variant=spec.variant,
        assets=spec.assets,
        params=spec.defaults,
    ))
    assert _unet_name(built) == "turbo.safetensors"
    lora = [n for n in built.workflow.values() if n["class_type"] == "LoraLoaderModelOnly"]
    assert lora and lora[0]["inputs"]["lora_name"] == "turbo-lora.safetensors"


def test_builtin_turbo_id_falls_back_without_variant():
    """Direct builder calls without a variant still know the built-in turbo ids."""
    built = build_anima_task(_task(model_id="anima-turbo", assets=TURBO_ASSETS))
    assert _unet_name(built) == "turbo.safetensors"


def test_explicit_base_variant_beats_builtin_turbo_id():
    built = build_anima_task(_task(
        model_id="anima-turbo", variant="base", assets=TURBO_ASSETS,
    ))
    assert _unet_name(built) == "base.safetensors"
    assert not [n for n in built.workflow.values() if n["class_type"] == "LoraLoaderModelOnly"]


def test_apply_model_spec_merges_defaults_and_variant():
    from api.tasks.video_task import apply_model_spec

    spec = catalog.get_model("anima-turbo")
    task = _task(model_id="anima-turbo", params={"cfg": 9.0}, assets={}, variant=None)
    apply_model_spec(task, spec)
    assert task.variant == "turbo"
    assert task.assets == dict(spec.assets)
    assert task.params["cfg"] == 9.0
    assert task.params["steps"] == spec.defaults["steps"]


def test_size_step_optional_uses_default(tmp_path):
    entry = _new_image("no-step")
    entry["size"].pop("step")
    path = _write(tmp_path, {"no-step": entry})
    catalog.load_model_config(path)
    assert catalog.get_model("no-step").size.step == 8


def test_unknown_nested_keys_and_types_rejected(tmp_path):
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(_write(tmp_path, {
            "bad-defaults": _new_image("bad-defaults", defaults={"steps": 1, "step": 4}),
        }))
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(_write(tmp_path, {
            "bad-sampler": _new_image("bad-sampler", defaults={"steps": 1, "sampler": 5}),
        }))
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(_write(tmp_path, {
            "bad-assets": _new_image("bad-assets", assets={"unet": "x.safetensors", "foo": "y.safetensors"}),
        }))


def test_model_card_and_image_summary_expose_config_fields(tmp_path):
    from api.openai.images import _image_task_summary
    from api.openai.v1 import _model_card

    path = _write(tmp_path, {
        "my-anima": _new_image("my-anima", description="hello", output_mime="image/webp"),
    })
    catalog.load_model_config(path)
    spec = catalog.get_model("my-anima")
    assert _model_card(spec.id, 0)["description"] == "hello"
    assert _image_task_summary(_task(output_mime="image/webp"))["media_type"] == "image/webp"


def test_h3_defaults_flow_into_sampler(monkeypatch):
    from api.workflows.h3 import build_h3_task

    for key in ("H3_STEPS", "H3_SAMPLER", "H3_SCHEDULER"):
        monkeypatch.delenv(key, raising=False)
    task = GenerationTask(
        task_id="video_cfg",
        status="queued",
        prompt="p",
        task_type="t2va",
        width=512,
        height=512,
        length=39,
        seed=1,
        model_id="minimax-h3",
        modality="video",
        params={"steps": 5, "sampler": "dpmpp_2m", "scheduler": "karras"},
        speed="auto",
    )
    built = build_h3_task(task)
    sampler = next(
        n for n in built.workflow.values() if n["class_type"] == "KSampler"
    )
    assert sampler["inputs"]["steps"] == 5
    assert sampler["inputs"]["sampler_name"] == "dpmpp_2m"
    assert sampler["inputs"]["scheduler"] == "karras"


@pytest.mark.asyncio
async def test_video_route_uses_spec_defaults(tmp_path, monkeypatch):
    path = _write(tmp_path, {
        "minimax-h3": {
            "defaults": {"width": 512, "height": 512, "seconds": 2.0},
        },
    })
    catalog.load_model_config(path)
    import api.openai.v1 as v1

    captured = {}

    async def fake_submit(task):
        captured["task"] = task
        return task

    monkeypatch.setattr(v1, "submit_video_task", fake_submit)

    class Request:
        headers = {}

        async def json(self):
            return {"model": "minimax-h3", "prompt": "a cat"}

    response = await v1.create_video(Request())
    assert response.status == 200
    body = json.loads(response.text)
    assert body["size"] == "512x512"
    assert body["seconds"] == str(56 / 24)


def test_cross_builder_override_drops_inherited_defaults(tmp_path):
    path = _write(tmp_path, {
        "qwen-image-2.1": {"builder": "anima", "tasks": ["t2i"]},
    })
    catalog.load_model_config(path)
    spec = catalog.get_model("qwen-image-2.1")
    assert spec.family == "anima"
    assert "resolution" not in spec.defaults
    assert spec.defaults["steps"] > 0


def test_h3_rejects_turbo_variant(tmp_path):
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(_write(tmp_path, {
            "h3-turbo": {
                "builder": "h3",
                "modality": "video",
                "tasks": ["t2va"],
                "variant": "turbo",
            },
        }))


def test_image_defaults_apply_n_and_seed(tmp_path):
    from api.openai.images import _normalize

    path = _write(tmp_path, {
        "my-anima": _new_image("my-anima", max_n=2, defaults={"steps": 1, "n": 2, "seed": 7}),
    })
    catalog.load_model_config(path)
    out = _normalize(catalog.get_model("my-anima"), {"prompt": "x"}, edit=False)
    assert out["n"] == 2
    assert out["seed"] == 7


@pytest.mark.asyncio
async def test_legacy_video_route_uses_spec_defaults(tmp_path, monkeypatch):
    from api.models import video
    from api.catalog import get_model

    path = _write(tmp_path, {
        "minimax-h3": {
            "defaults": {"width": 512, "height": 512, "seconds": 2.0, "seed": 7},
        },
    })
    catalog.load_model_config(path)

    captured = {}

    class Manager:
        def create(self, task):
            captured["task"] = task

    monkeypatch.setattr(video, "get_video_manager", lambda: Manager())

    async def noop(*args, **kwargs):
        return None

    monkeypatch.setattr(video, "_run_video_task", noop)
    monkeypatch.setattr(video, "_emit_websocket_event", noop)

    class Request:
        def __init__(self, body):
            self._body = body

        async def json(self):
            return self._body

    response = await video.create_video_task(Request({"prompt": "a cat"}))
    assert response.status == 200
    body = json.loads(response.text)
    assert (body["width"], body["height"]) == (512, 512)
    task = captured["task"]
    assert task.seed == 7
    assert task.length == get_model("minimax-h3").frames_for_seconds(2.0)

    captured.clear()
    await video.create_video_task(Request({"prompt": "a cat", "width": 768}))
    assert captured["task"].width == 768

    # Pydantic coerces explicit string numerics before they reach the task.
    captured.clear()
    response = await video.create_video_task(Request({
        "prompt": "a cat", "width": "640", "height": "640",
        "duration": "3", "seed": "9",
    }))
    assert response.status == 200
    body = json.loads(response.text)
    assert (body["width"], body["height"], body["duration"]) == (640, 640, 3.0)
    task = captured["task"]
    assert (task.width, task.height, task.seed) == (640, 640, 9)
    assert task.length == get_model("minimax-h3").frames_for_seconds(3.0)

    # Non-object bodies are a 400, not an uncaught AttributeError.
    response = await video.create_video_task(Request([]))
    assert response.status == 400

    # The legacy route remains H3-only; a model field is ignored.
    captured.clear()
    response = await video.create_video_task(Request({"prompt": "a cat", "model": [1]}))
    assert response.status == 200
    assert captured["task"].model_id == "minimax-h3"


def test_image_defaults_n_must_fit_max_n(tmp_path):
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(_write(tmp_path, {
            "bad-n": _new_image("bad-n", defaults={"steps": 1, "n": 4}),
        }))
    with pytest.raises(catalog.ModelConfigError):
        catalog.load_model_config(_write(tmp_path, {
            "zero-n": _new_image("zero-n", defaults={"steps": 1, "n": 0}),
        }))
