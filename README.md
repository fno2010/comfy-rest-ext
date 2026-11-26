# Comfy-REST-Ext

ComfyUI REST API 扩展，通过 Custom Node 机制向 ComfyUI 补充缺失的 REST API 端点。

Roadmap: [ROADMAP.md](ROADMAP.md) — v0.8.0 focuses on deployment-agnostic server, standalone CLI, and an installable agent skill.

## 功能

- **OpenAI 兼容视频生成 API** — T2V / I2V / R2V（图像或视频参考）生成、任务持久化、历史查询（MiniMax-H3）
- **OpenAI 兼容图片生成 API** — 同步 `/v1/images/generations`、Qwen-Image 2.1 编辑、Anima/Qwen-Image 2.1 模型目录
- **See-through 图层分解** — 单图 → 语义图层、depth、ZIP 资产与服务端 PSD；模型节点以外部 `ComfyUI-See-through` 依赖声明
- **任务面板** — 单页 Web UI，显示视频/图片任务列表、进度、错误和生成结果，并可直接通过 OpenAI 兼容端点提交图片/视频任务
- **模型下载** — 从 CivitAI、HuggingFace、直链下载模型到本地
- **模型管理** — 递归列出模型、获取元数据、删除模型
- **工作流依赖安装** — 从 workflow JSON 解析依赖并自动安装
- **依赖检查** — 检查节点依赖是否满足
- **快照管理** — 快照导入/导出/对比
- **节点打包** — 将节点打包为 zip
- **节点验证** — ruff 安全检查
- **前端 PR 缓存** — 管理前端 PR 构建缓存
- **CLI 工具** — `comfy-rest-ext-cli` 命令行客户端

## 安装

将 **server 子项目**软链接到 ComfyUI 的 `custom_nodes` 目录：

```bash
ln -s /path/to/comfy-rest-ext/server $COMFYUI/custom_nodes/comfy-rest-ext
```

CLI 是独立子项目，不需要 ComfyUI 的 Python 环境：

```bash
uv tool install /path/to/comfy-rest-ext/cli
# 或 pipx install /path/to/comfy-rest-ext/cli
# 或 uvx --from /path/to/comfy-rest-ext/cli comfy-rest-ext --help
```

Python 包是过渡/reference 客户端；无 Python 的静态单文件 CLI 由 `cli-go/` 提供，并作为 GitHub Release 的 `comfy-rest-ext-<os>-<arch>` 资产发布。PyInstaller 不满足静态二进制验收，不纳入交付路径。

本地构建：

```bash
cd cli-go
./build.sh
./dist/comfy-rest-ext --version
ldd dist/comfy-rest-ext   # not a dynamic executable
```

## Clean acceptance

```bash
COMFY_REST_EXT_CLI=/path/to/comfy-rest-ext-linux-amd64 \
COMFY_REST_EXT_BASE_URL=https://comfy.example \
./scripts/acceptance-clean.sh
```

## Agent skill

安装 skill：

```bash
npx skills add fno2010/comfy-rest-ext --skill comfy-rest-ext
```

skill 不再默认信任 `PATH`。它通过 `skills/comfy-rest-ext/scripts/bootstrap-cli.sh` 读取 `cli-version`，解析精确版本的静态二进制，校验 checksum，并把版本持久化到 `$XDG_DATA_HOME/comfy-rest-ext/versions/`。默认安装会在新版本落地后更新 `latest` 和 `~/.local/bin/comfy-rest-ext`（不会覆盖外部文件），并回收旧版本；`.cache` 只放下载临时文件。不要求 Python/uv/pipx 或本地 ComfyUI。

人类用户也可以直接使用同一个 bootstrap：

```bash
./skills/comfy-rest-ext/scripts/bootstrap-cli.sh
comfy-rest-ext --version
```

默认模式会安装当前 pin 的 static binary 并建立稳定命令。`uv tool install` / `pipx` 只用于维护历史 Python 参考 CLI，不是首选安装路径。

### 升级已安装的 skill 和 CLI

CLI 版本由 skill 内的 `cli-version` 固定。升级 skill 后，下一次解析客户端会自动使用新 pin；正常情况下不需要手动清缓存。

```bash
# 项目内安装（在项目根目录执行）
npx skills update comfy-rest-ext

# 全局安装
npx skills update -g comfy-rest-ext

npx skills list          # 或 npx skills list -g
```

诊断当前解析结果：

```bash
# 在 skill 目录运行；只读，不下载
./scripts/bootstrap-cli.sh --check

# 强制重装当前 pin；仅用于修复损坏安装
./scripts/bootstrap-cli.sh --refresh

# 显式回收旧版本，默认 keep=2
./scripts/bootstrap-cli.sh --gc
```

`--check` 会同时报告 `COMFY_REST_EXT_CLI`、`PATH`、`$XDG_DATA_HOME` 和 `latest`/链接状态。版本不匹配的客户端会被忽略；skill 应使用 bootstrap 返回的路径，而不是裸 `comfy-rest-ext`。

如果历史上使用 Python CLI（`comfy-rest-ext-cli`），它没有匹配的 `--version` 时会被忽略并回退到受管静态二进制；升级/维护 Python 版可以用 `uv tool upgrade comfy-rest-ext-cli` 或 `pipx upgrade comfy-rest-ext-cli`，但这不是新安装的推荐入口。

默认模型由 registry 决定，可用 `COMFY_REST_DEFAULT_MODEL` 显式指定；未配置时选择首个已注册视频模型。模型 adapter 的时长/任务/workflow 契约见 [`docs/adapter-contract.md`](docs/adapter-contract.md)。

### See-through 图层分解依赖

`see-through` 模型只有在 ComfyUI 已加载 `ComfyUI-See-through` 自定义节点时才会出现在
`/v1/models`。该节点作为模型硬依赖声明在 catalog 中；扩展提供发现和 pinned 安装，但 release
artifact 不包含节点源码。推荐通过 provisioning 流程安装：

```bash
curl 'http://HOST:8188/v2/extension/capabilities?model=see-through'
curl -X POST http://HOST:8188/v2/extension/provision \
  -H 'Content-Type: application/json' \
  -d '{"capabilities":["model.see-through.node_pack"],"authorized":true}'
# restart_required=true 时重启 ComfyUI
```

该 install spec 固定为：

```text
repo:    https://github.com/fno2010/ComfyUI-See-through.git
commit:  88163e0acb07d198276d25bd65538174b3897b26
target:  ComfyUI-See-through
requirements: requirements.txt
```

也可以手动按这个 URL + commit clone 并安装 `requirements.txt`。本地开发可以用自己的 checkout 或 symlink 替换，公开部署示例应使用上面的 Git URL + commit，避免依赖本机路径。

节点首次运行会把 LayerDiff/深度模型下载到 ComfyUI 的 `models/SeeThrough`（或 HuggingFace
缓存）。服务端 PSD 导出需要 `psd-tools`，已列入 `server/pyproject.toml` 依赖；ZIP
下载不依赖它。`exclude_tags` 需要本仓库维护的 See-through fork；旧版节点没有该输入。

## 快速验证

启动 ComfyUI 后，访问健康检查端点：

```bash
curl http://127.0.0.1:8188/v2/extension/health
# {"status": "ok", "extension": "comfy-rest-ext"}
```

## 任务面板

启动 ComfyUI 后打开：

```text
http://<host>:8188/v2/extension/ui
```

`/ui` 会 302 到同一页面。面板按需刷新（有活跃任务时 2s，否则 5s；页面隐藏时暂停），展示：

- 视频任务（`GET /v1/videos`）、图片任务（`GET /v2/extension/image`）和图层任务（`GET /v2/extension/layers`）
- 状态、进度条、当前节点、ETA、耗时、错误
- 视频播放和图片缩略图/大图预览；图层任务显示最终合成预览 + 每层缩略图，并单独提供 `Layers ZIP` / `PSD` 下载
- 分页、每页数量、按状态/类型/模型筛选、搜索、排序
- Models 弹窗直接读取 `/v1/models`，以卡片展示并支持一键筛选，不跳转 JSON
- `+ Image` / `+ Video` / `+ Layers` 弹窗直接提交生成任务：图片走 `POST /v1/images/generations` + `Prefer: respond-async`，视频走 `POST /v1/videos`，图层分解走 `POST /v2/extension/layers/decompose`；提交后任务立即进入列表并可跟踪进度
- 参考输入：Qwen-Image 2.1 的 image edit 支持 1–16 张参考图；视频支持 `First frame (I2V)` 单图、`Reference images (R2V)` 多图，以及 H3 的参考视频（`reference_video` capability，最多 3 个，prompt 用 `<Video N>`）。

面板只请求扩展自身和 OpenAI 兼容端点：

```text
GET /v1/videos
GET /v1/videos/{id}/content
GET /v2/extension/image
GET /v2/extension/image/{id}/content?index=N
```

不调用 ComfyUI 的 `/view`、`/prompt`、`/object_info`，也不依赖 ComfyUI 前端 SDK。

## 模型配置（models.json）

内置模型定义在 `api/catalog.py`，可在 ComfyUI 的 system user 目录下放置 `models.json` 覆盖或新增模型，无需改代码：

```text
<system_user_directory("comfy_rest_ext")>/models.json
```

也可用 `COMFY_REST_MODEL_CONFIG=/path/to/models.json` 指定其他路径。配置在扩展加载时读取一次，修改后重启 ComfyUI。默认路径解析为 ComfyUI 用户目录下的 `__comfy_rest_ext/models.json`（例如 `ComfyUI/user/__comfy_rest_ext/models.json`）。

```json
{
  "models": {
    "anima-base": {
      "assets": {
        "unet": "anima-base-v1.0.safetensors",
        "text_encoder": "qwen_3_06b_base.safetensors",
        "vae": "qwen_image_vae.safetensors"
      },
      "defaults": {"steps": 36, "cfg": 4.5}
    },
    "my-anima": {
      "builder": "anima",
      "modality": "image",
      "tasks": ["t2i"],
      "aliases": ["my-anima-alt"],
      "alias_tasks": {"my-anima-alt": "t2i"},
      "defaults": {"steps": 30, "cfg": 4.0},
      "capabilities": ["negative_prompt", "n", "seed"],
      "assets": {
        "unet": "anima-base-v1.0.safetensors",
        "text_encoder": "qwen_3_06b_base.safetensors",
        "vae": "qwen_image_vae.safetensors"
      },
      "size": {
        "default_width": 1024,
        "default_height": 1024,
        "min_width": 512,
        "min_height": 512,
        "max_width": 1536,
        "max_height": 1536,
        "step": 16,
        "max_pixels": 2359296,
        "default_megapixels": 1.0
      },
      "max_n": 8,
      "output_mime": "image/png",
      "timeout_s": 900
    }
  }
}
```

字段说明：

| 字段 | 说明 |
|---|---|
| `builder` | 内置：`h3` / `anima` / `qwen_image_21`；也可用 `module:function` 从配置加载新 builder（如 `my_pkg.builder:build_task`）。动态 builder 必须同时声明 `modality` 和 `tasks`；其 `defaults`/`assets` 不做内置白名单校验。models.json 是受信任的本地配置，导入模块等同于执行本地代码 |
| `modality` | `video`、`image` 或 `layers` |
| `tasks` | 如 `["t2va","fl2va","r2v"]` 或 `["t2i","edit"]` |
| `aliases` / `alias_tasks` | 兼容别名及别名对应 task；提供 `aliases` 时会替换旧列表，未显式给出的 `alias_tasks` 会按新 aliases 过滤 |
| `defaults` | 覆盖模型默认参数（图片：steps/cfg/sampler/scheduler/negative_prompt/n/seed/lora_strength，qwen_image_21 另支持 resolution；视频：width/height/seconds/steps/sampler/scheduler/seed/ref_image_size） |
| `assets` | 模型文件名；键随 builder 不同（见下） |
| `size` | 图片模型必需；字段对应 `SizePolicy`，覆盖时与现有策略合并 |
| `capabilities` | 如 `negative_prompt` / `n` / `seed` / `alpha` / `edit` / `reference_video` |
| `acceleration` | 模型可用的加速方法白名单：`"*"` 或方法 id 列表；省略表示不支持 acceleration。只影响 `/v1/videos` 的 speed 校验和 schema 过滤 |
| `variant` | `base` 或 `turbo`；仅图片 builder 使用（`h3` 只接受 `base`），显式设置优先于内置 turbo id 回退，否则 `turbo_unet` / `turbo_lora` 不会被使用 |
| `max_n` / `timeout_s` / `output_mime` / `description` | 请求上限、任务超时、输出 MIME、模型说明 |

校验规则：内置 `builder` 与 `modality` 必须匹配（`h3`→video，`anima`/`qwen_image_21`→image）；`tasks` 必须是该 builder 支持的集合。动态 `module:function` builder 由配置声明 `modality`/`tasks`，其 `defaults`/`assets` 键不做内置白名单校验。新图片模型必须提供正数 `defaults.steps` 与 `size`；未知字段、类型错误、别名冲突、空 model id、builder 导入失败都会让整份配置被拒绝并回滚（动态 builder 注册也会回滚）。

`assets` 键：

- `h3`: `unet`, `ref2va`, `text_encoder`, `video_vae`, `audio_vae`, `turbo_lora`
- `anima`: `unet`, `turbo_unet`, `text_encoder`, `vae`, `turbo_lora`
- `qwen_image_21`: `unet`, `turbo_unet`, `text_encoder`, `vae`

优先级：**环境变量 > models.json `assets` > 内置默认值**；已有部署的 `H3_*` / `ANIMA_*` / `QWEN_IMAGE_21_*` 环境变量保持不变。`turbo_unet` / `turbo_lora` 只有在模型 `variant: "turbo"`（或内置 turbo id）时才会被使用。视频 `defaults` 同时作用于 `/v1/videos` 与扩展自定义端点 `/v2/extension/video/generate`，请求中显式给出的字段优先。配置错误会回滚到内置注册表并在日志中报告，不会留下半应用的模型列表。

## CLI 工具

`comfy-rest-ext-cli` 同时覆盖 OpenAI 兼容 API 和扩展自定义 API。

**零外部依赖**——仅使用 Python 标准库（`urllib.request`），任何 Python 3.10+ 环境无需安装任何第三方包即可运行：

```bash
# 直接运行（无需安装）
python3 -m cli --help
```

### 命令结构

| Group | Commands |
|---|---|
| `models` | `list` / `get` / `all` / `info` / `delete` |
| `videos` | `generate` / `status` / `list` / `wait` / `content` / `delete` |
| `images` | `generate` / `edit` / `list` / `status` / `content` |
| `layers` | `decompose` / `list` / `status` / `wait` / `content` / `psd` / `preview` |
| `downloads` | `create` / `status` / `list` / `cancel` |
| `deps` | `install` / `status` / `check-workflow` / `check-node` / `restore` |
| `snapshot` | `export` / `import` / `diff` / `list` |
| `nodes` | `list` / `pack` / `validate` / `init` |
| `pr-cache` | `list` / `size` / `delete` / `clear --confirm` |
| `health` | 无子命令 |
| `config` | `list` / `set` / `use` / `get` / `path` |
| `capabilities` / `doctor` | capability 与 provisioning backend 诊断 |
| `provision` | 安装已声明的 capability |
| `restart` / `wait-reconnect` | 受控重启与 boot_id 重连 |

旧的扁平命令（`generate` / `status` / `list` / `wait` / `image` / `image-edit` / `images` / `image-status` / `download` / `download-status`）保留为别名。`models` 和 `images` 不带子命令时仍然执行列表。

### 示例

```bash
# 健康检查 / 模型
comfy-rest-ext-cli health
comfy-rest-ext-cli capabilities --model minimax-h3
comfy-rest-ext-cli doctor
comfy-rest-ext-cli provision attention.flash --yes --retry-task video_xxxx
comfy-rest-ext-cli restart --yes --retry-task video_xxxx --timeout 300
comfy-rest-ext-cli wait-reconnect --since-boot <old-boot-id> --retry-task video_xxxx --timeout 300
comfy-rest-ext-cli models
comfy-rest-ext-cli models get anima-base
comfy-rest-ext-cli models all --folder diffusion_models
comfy-rest-ext-cli models info anima-base-v1.0.safetensors

# 视频（canonical 路径）
comfy-rest-ext-cli videos generate "a cat walking on the moon"
comfy-rest-ext-cli videos generate "make it cinematic" --image ref.png
comfy-rest-ext-cli videos generate "Use <Picture 1> as style" \
  --image ref1.png --image ref2.png
comfy-rest-ext-cli videos generate "Use <Video 1> as motion reference" \
  --video ref.mp4 --multipart
comfy-rest-ext-cli videos status video_xxxx
comfy-rest-ext-cli videos list
comfy-rest-ext-cli videos wait video_xxxx --timeout 300
comfy-rest-ext-cli videos generate "a paper boat in a stream" --format webm
comfy-rest-ext-cli videos content video_xxxx --out out.webm
comfy-rest-ext-cli videos delete video_xxxx
comfy-rest-ext-cli videos retry video_xxxx

# 图片
comfy-rest-ext-cli images generate "a red fox" --model anima-turbo --size 1024x1024
comfy-rest-ext-cli images edit "replace <image1> background with snow" \
  --image input.png --model qwen-image-2.1
comfy-rest-ext-cli images list
comfy-rest-ext-cli images status image_xxxx
comfy-rest-ext-cli images content image_xxxx --index 0 --out out.png

# 图层分解（See-through）
comfy-rest-ext-cli layers decompose character.png --model see-through \
  --resolution 1024 --steps 20
# 角色明确没有翅膀/尾巴时，生成后丢弃这些可选的 tag（固定 13 帧仍会计算）：
comfy-rest-ext-cli layers decompose character.png --model see-through \
  --resolution 1024 --steps 20 --exclude-tags wings,tail
comfy-rest-ext-cli layers wait layers_xxxx --timeout 600
comfy-rest-ext-cli layers content layers_xxxx --out layers.zip
comfy-rest-ext-cli layers psd layers_xxxx --out layers.psd

# 模型下载
comfy-rest-ext-cli downloads create https://civitai.com/models/123
comfy-rest-ext-cli downloads list --status all
comfy-rest-ext-cli downloads cancel dl_xxxx

# 依赖 / 快照 / 节点 / PR 缓存
comfy-rest-ext-cli deps check-workflow --workflow workflow.json
comfy-rest-ext-cli deps install --workflow workflow.json
comfy-rest-ext-cli deps check-node --node KSampler
comfy-rest-ext-cli snapshot export my-snapshot --include-models
comfy-rest-ext-cli snapshot list
comfy-rest-ext-cli nodes list
comfy-rest-ext-cli nodes validate comfy-rest-ext
comfy-rest-ext-cli pr-cache size

# 所有命令支持 --json；全局 --timeout 控制单次 HTTP 请求超时
comfy-rest-ext-cli --json videos list
comfy-rest-ext-cli --timeout 120 models all

# 持久 profile（写入 ~/.config/comfy-rest-ext/config.toml，权限 0600）
comfy-rest-ext-cli config set prod base_url https://comfy.example
comfy-rest-ext-cli config set prod api_key -   # 从 stdin 读 token，不回显
comfy-rest-ext-cli config use prod
comfy-rest-ext-cli --json config list

覆盖顺序：`CLI flag > 环境变量 > profile > 默认值`。可用变量：

```text
COMFY_REST_EXT_PROFILE
COMFY_REST_EXT_CONFIG
COMFY_REST_EXT_BASE_URL
COMFY_REST_EXT_API_KEY
COMFY_REST_EXT_TIMEOUT
COMFY_REST_EXT_DEFAULT_MODEL
```

Agent 调用约定：

- 默认非交互；写操作需要显式 `--yes`
- 成功输出保持原始 JSON（`--json`），失败在 stderr 输出：
  ```json
  {"ok": false, "error": {"code": "api_error", "status": 409, "message": "...", "exit_code": 6}}
  ```
- 退出码：`0` 成功，`1` 操作失败，`2` 参数/配置，`3` 认证/权限，`4` 未找到，`5` 网络/瞬时失败，`6` 冲突/需要恢复。

# 指向非默认 ComfyUI 地址
comfy-rest-ext-cli --base-url http://192.168.1.10:8188 models
```

`videos generate --multipart` 会用 multipart 上传参考图（接线 `create_video_multipart`）；结构化 speed 会序列化为 JSON 字段，与 JSON 模式的 acceleration 语义一致。`--timeout` 放在子命令前是 HTTP 超时；`videos wait --timeout` 是等待任务完成的时间。

`videos generate --format auto|mp4|mkv|webm` 选择容器，`--codec auto|h264|av1` 选择编码；映射到 ComfyUI `SaveVideo`。WebP 不是视频容器，当前不支持。`videos generate` 是异步的，所以没有 `--out`；用 `videos content --out` 下载，省略 `--out` 时按任务的 media type 选择 `.webm`/`.mkv`/`.mp4`。图片当前固定 PNG，`images generate --out` 的扩展名不会转码；`--n > 1` 时第一张写入精确路径，后续追加 `_2`、`_3`。

CLI 加速输入有三类：

```bash
# 1. 方法选择 + dot-path 参数
comfy-rest-ext-cli videos generate "a red cube" \
  --block-cache fbc --block-cache.threshold 0.12 --block-cache.start_step 2

# 2. 完整 JSON / 文件
comfy-rest-ext-cli videos generate "a cube" \
  --speed-json '{"turbo":{"method":"lightx2v-4step-v1.3","params":{"strength":1.0}}}'
comfy-rest-ext-cli videos generate "a cube" --speed-file speed.json
comfy-rest-ext-cli videos generate "a cube" --speed-json @speed.json

# 3. schema preset（当前 auto/none/te-speed/sol-stack）
comfy-rest-ext-cli videos generate "a cube" --preset sol-stack
```

dot-path 参数会先按 `/v2/extension/acceleration/schema` 校验维度、方法、类型、范围和 choices；flat flag 不再硬编码 method choices，同样由 schema 校验。新增 **method** 不需要改 CLI；新增 **维度** 仍应新增一个正式 CLI flag（以及后端维度登记）。

`--preset` 也从同一 schema 读取，当前值等价于 legacy speed 字符串，并保留 `auto` 的服务端 env 语义。`--speed-json`/`--speed-file`/`--preset` 不能与其它加速输入混用；multipart 下 composable 对象同样可用。

逐方法支持状态、节点/包依赖与 smoke 记录见 [`docs/acceleration-methods.md`](docs/acceleration-methods.md)。

```bash
# 4-step LightX2V Turbo LoRA（默认 4 步、shift 6/3、euler/simple）
# 面向 FL2V/I2V 效果最好；复杂 T2V 4-step 建议先 A/B
comfy-rest-ext-cli videos generate "a red cube" --turbo lightx2v-4step-v1.3
```

环境变量：`COMFY_REST_EXT_BASE_URL`（默认 `http://127.0.0.1:8188`）、`COMFY_REST_EXT_TIMEOUT`（默认 `60`）。

## 图片生成（OpenAI Images API）

服务端按模型 id 路由到对应的 ComfyUI workflow builder。图片模型：

| model id | 后端 | 任务 | 默认 |
|---|---|---|---|
| `anima-base` | Anima Base v1.0 (2B) | `t2i`, `img2img` | 1024², 30 steps, cfg 4 |
| `anima-turbo` | Anima Turbo v1.0 (2B) | `t2i`, `img2img` | 1024², 8 steps, cfg 1 |
| `qwen-image-2.1` | Qwen-Image 2.1 (7B) | `t2i`, `edit` | 1024², 25 steps, cfg 1 |
| `qwen-image-2.1-turbo` | Qwen-Image 2.1 Turbo | `t2i`, `edit` | 1024², 8-step ManualSigmas |

`qwen-image-2.1` 需要 ComfyUI >= 0.37.0；Anima 在当前 0.30.0 已有架构支持，但仍建议统一升级后验证。

### 同步生成

```bash
curl -X POST http://host:8188/v1/images/generations \
  -H "Content-Type: application/json" \
  -d '{
    "model": "anima-base",
    "prompt": "masterpiece, best quality, 1girl, ...",
    "size": "1024x1024",
    "response_format": "b64_json"
  }'
```

响应：

```json
{"created": 1792590000, "model": "anima-base", "size": "1024x1024",
 "data": [{"b64_json": "...", "revised_prompt": "..."}]}
```

扩展字段：`negative_prompt`、`seed`、`steps`、`cfg`、`sampler`、`scheduler`、`aspect_ratio`、`megapixels`、`resolution`（edit）、`n`。`size` 支持 `WIDTHxHEIGHT` 或 `auto`；`response_format` 支持 `b64_json`（默认）和 `url`。

异步提交（立即返回任务记录，不等待生成完成）：

```bash
curl -X POST http://host:8188/v1/images/generations \
  -H "Content-Type: application/json" \
  -H "Prefer: respond-async" \
  -d '{"model":"anima-base","prompt":"...","size":"1024x1024"}'
# HTTP 202
# {"id":"image_...","status":"queued",...}
# Location: /v2/extension/image/image_...
```

面板的 `+ Image` 表单使用的就是这条路径。

### 编辑 / img2img

Qwen-Image 2.1 使用 instruction edit（参考图条件），Anima 使用标准 latent img2img
（VAEEncode + partial denoise），两者都走 `/v1/images/edits`，但语义不同：

- Qwen：可以用 `<image1>`… 指令编辑；`image1` 是被编辑图。
- Anima：`image` 是初始图，prompt 应描述**期望的完整画面**；`denoise` 控制保留程度，
  默认 `0.55`，越高越偏离原图、越低越接近原图。它不会像 Qwen 那样可靠执行“只改背景”的指令。

```bash
curl -X POST http://host:8188/v1/images/edits \
  -F model=qwen-image-2.1 \
  -F prompt='Keep <image1> unchanged, put the shirt from <image2> on the character' \
  -F image=@portrait.png \
  -F image=@shirt.png
```

`mask` 暂不支持：Qwen-Image 2.1 的编辑通过 prompt + 参考图（`<image1>`…`<imageN>`）完成，和 OpenAI mask 语义不同。

### 异步任务

长任务（2K、`n>1`、编辑）可走异步端点：

```bash
curl -X POST http://host:8188/v2/extension/image/generate \
  -H "Content-Type: application/json" \
  -d '{"model":"qwen-image-2.1","prompt":"...","size":"2048x2048"}'
# {"id":"image_...","status":"queued",...}

curl http://host:8188/v2/extension/image/image_...
```

### CLI

```bash
python3 -m cli image "masterpiece, 1girl, ..." --model anima-base \
  --size 1024x1024 --out cat.png

python3 -m cli image-edit "put <image2> on <image1>" \
  --image portrait.png --image shirt.png --out edited.png

python3 -m cli images                 # list image tasks
python3 -m cli image-status image_... # show one image task
```

`comfy-rest-ext-cli list` 只列出视频任务；图片任务用 `images` / `image-status` 查询（对应 `/v2/extension/image`）。

---

## API 文档

### 模型下载 `/v2/extension/model/download`

#### 创建下载任务

```bash
POST /v2/extension/model/download
Content-Type: application/json

{
  "url": "https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors",
  "folder": "checkpoints",
  "filename": "sd_xl.safetensors"  // 可选
}
```

**支持的 URL 类型：**
- **HuggingFace**: `https://huggingface.co/{org}/{repo}/resolve/{branch}/{filename}`
- **CivitAI**: `https://civitai.com/models/{id}` 或 `https://civitai.com/models/{id}?modelVersion={version_id}`
- **直链**: 任何 HTTP/HTTPS 下载链接

**响应：**
```json
{
  "task_id": "4353b883-88d0-401c-a66a-0fab1437ca28",
  "status": "queued",
  "url": "https://...",
  "folder": "checkpoints",
  "filename": "sd_xl.safetensors"
}
```

#### 查询下载状态

```bash
GET /v2/extension/model/download/{task_id}
```

**响应：**
```json
{
  "task_id": "4353b883-88d0-401c-a66a-0fab1437ca28",
  "status": "completed",
  "progress": 1.0,
  "url": "https://...",
  "downloaded_bytes": 28839,
  "total_bytes": 28839,
  "local_path": "/basedir/models/checkpoints/README.md",
  "error": null
}
```

**状态值：** `queued` | `downloading` | `completed` | `failed` | `cancelled`

#### 取消下载任务

```bash
DELETE /v2/extension/model/download/{task_id}
```

#### 列出所有下载任务

```bash
GET /v2/extension/model/download
```

---

### 模型管理 `/v2/extension/models`

#### 列出所有模型

```bash
GET /v2/extension/models/all?include_hash=false&folder=checkpoints
```

**参数：**
- `include_hash` (bool): 是否计算文件 hash（默认 false）
- `folder` (string): 筛选特定文件夹类型

**响应：**
```json
{
  "models": [
    {
      "name": "sd_xl_base_1.0.safetensors",
      "path": "sd_xl_base_1.0.safetensors",
      "full_path": "/basedir/models/checkpoints/sd_xl_base_1.0.safetensors",
      "folder": "checkpoints",
      "size": 46149344974,
      "hash": "a1e637f7c2b1b0a9305ae4f6d0904143f1f79fee3d182417d39e7cf9f3838124",
      "metadata": {"__metadata__": {"model_version": "2.3.0", ...}}
    }
  ],
  "total": 2,
  "folders": ["checkpoints", "vae", "loras"]
}
```

#### 获取模型元数据

```bash
GET /v2/extension/models/info?path=LTX-Video/ltx-2.3-22b-dev.safetensors
```

**响应：**
```json
{
  "name": "ltx-2.3-22b-dev.safetensors",
  "path": "LTX-Video/ltx-2.3-22b-dev.safetensors",
  "full_path": "/basedir/models/checkpoints/LTX-Video/ltx-2.3-22b-dev.safetensors",
  "size": 46149344974,
  "hash": "a1e637f7...",
  "metadata": {"__metadata__": {"model_version": "2.3.0", ...}},
  "created": 1742332800.0,
  "modified": 1742332800.0
}
```

#### 删除模型

```bash
DELETE /v2/extension/models/{path}?force=false
```

**参数：**
- `force` (bool): 强制删除（跳过保护检查）

---

### 自定义节点 `/v2/extension/nodes`

#### 列出所有节点

```bash
GET /v2/extension/nodes/list
```

**响应：**
```json
{
  "nodes": [
    {
      "name": "comfyui-manager",
      "path": "/basedir/custom_nodes/comfyui-manager",
      "has_init": true,
      "is_git": true
    }
  ],
  "count": 15
}
```

#### 打包节点

```bash
POST /v2/extension/nodes/pack
Content-Type: application/json

{
  "node_name": "comfyui-manager",
  "respect_comfyignore": true
}
```

#### 验证节点

```bash
POST /v2/extension/nodes/validate
Content-Type: application/json

{
  "node_name": "comfyui-manager"
}
```

**响应：**
```json
{
  "node_name": "comfyui-manager",
  "valid": true,
  "errors": [],
  "warnings": [],
  "files_checked": 42
}
```

#### 初始化节点项目

```bash
POST /v2/extension/nodes/init
Content-Type: application/json

{
  "path": "/basedir/custom_nodes/my-custom-node"
}
```

---

### 工作流依赖 `/v2/extension/workflow/dependencies`

#### 检查依赖

```bash
POST /v2/extension/workflow/dependencies/check
Content-Type: application/json

{
  "workflow": {
    "1": {"class_type": "KSampler", ...},
    "2": {"class_type": "CLIPTextEncode", ...}
  }
}
```

**响应：**
```json
{
  "missing": ["some-missing-package"],
  "already_satisfied": ["torch", "numpy"],
  "can_run": false,
  "gpu_type": "cuda"
}
```

#### 安装依赖

```bash
POST /v2/extension/workflow/dependencies
Content-Type: application/json

{
  "workflow": {...},
  "async_install": true
}
```

#### 查询安装状态

```bash
GET /v2/extension/workflow/dependencies/{task_id}
```

---

### 前端 PR 缓存 `/v2/extension/frontend/pr-cache`

#### 列出缓存

```bash
GET /v2/extension/frontend/pr-cache
```

**响应：**
```json
{
  "cache": [
    {
      "name": "username-123-main",
      "path": "/home/user/.config/comfy-cli/pr-cache/frontend/username-123-main",
      "size": 104857600,
      "modified": 1742332800.0,
      "user": "username",
      "pr_number": 123,
      "branch": "main"
    }
  ],
  "total_size": 209715200,
  "count": 2
}
```

#### 删除指定缓存

```bash
DELETE /v2/extension/frontend/pr-cache/{pr_name}
```

#### 清空所有缓存

```bash
DELETE /v2/extension/frontend/pr-cache?confirm=true
```

---

## 项目结构

```
comfy-rest-ext/                 # monorepo; not itself a custom node
├── server/                     # ComfyUI custom node (server-side)
│   ├── __init__.py             # comfy_entrypoint
│   ├── api/                    # REST routes, tasks, workflows
│   ├── web/                    # dashboard asset
│   ├── tests/                  # server/unit tests
│   └── pyproject.toml
├── cli/                        # standalone HTTP-only CLI
│   ├── comfy_rest_ext_cli/
│   ├── tests/
│   └── pyproject.toml
├── contracts/                  # versioned HTTP/OpenAPI contract
├── skills/                     # installable agent skills
├── docs/                       # shared/project docs
├── ROADMAP.md
├── AGENTS.md
└── README.md
```

## 依赖

| 依赖 | 用途 | 状态 |
|------|------|------|
| aiohttp | HTTP 客户端 | ComfyUI 内置 |
| httpx | 异步 HTTP（流式下载） | 已安装 |
| huggingface_hub | HuggingFace 下载 | 已安装 |
| blake3 | 文件 hash | ComfyUI 内置 |
| pathspec | .comfyignore 解析 | 已安装 |

## WebSocket 事件

下载进度通过 WebSocket 推送：

```javascript
// 进度更新
{"event": "extension-model-download-progress", "data": {"task_id": "...", "progress": 0.45}}

// 下载完成
{"event": "extension-model-download-complete", "data": {"task_id": "...", "path": "checkpoints/model.safetensors"}}

// 下载失败
{"event": "extension-model-download-failed", "data": {"task_id": "...", "error": "File not found"}}

// 依赖安装完成
{"event": "extension-deps-install-complete", "data": {"task_id": "...", "installed": [...], "failed": [...]}}
```

## 文档

- [AGENTS.md](AGENTS.md) — 开发规范和编码指南
- [PLAN.md](PLAN.md) — 详细实现计划
- [RELEASING.md](RELEASING.md) — 版本规则与 release 流程

## API 文档

- [docs/comfy-rest-ext-api.md](docs/comfy-rest-ext-api.md) — **用户 API 文档**（本扩展提供的所有端点）

## 开发参考

- [docs/references/API.md](docs/references/API.md) — ComfyUI REST API 完整文档
- [docs/references/API-supplement-proposal.md](docs/references/API-supplement-proposal.md) — 新增 API 建议
- [docs/references/API-implementation-reference.md](docs/references/API-implementation-reference.md) — comfy_cli 实现参考
- [docs/references/openapi.yaml](docs/references/openapi.yaml) — OpenAPI 规范
