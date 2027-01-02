"""StoryForge 图片引擎适配层（接入视觉模板 v1.0）。

支持 local_comfyui（SD1.5 本地）、seedream（火山方舟云端）与 none。
所有锁定模板的画风、镜头比例与禁止项由 visual_templates 确定性注入：
- 角色母版 2:3 头到胯、人物占高 95%；本地 512x768 原生构图 + Hires 交付 1024x1536；
- 背景与 CG 16:9；Seedream 传明确像素尺寸，若返回比例不符只做中心裁切、绝不拉伸；
- Seedream 无独立 negative 参数，禁止项写入正向 prompt 的 Avoid 段；
- 已有原生 Alpha 通道的立绘不再二次抠图。
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / '.env')
except ImportError:
    pass

BASE = Path(os.environ.get("STORYFORGE_DATA", BASE_DIR)).resolve()
ASSET_DIR = BASE / 'uploads' / 'ai_assets'
COVER_DIR = BASE / 'uploads' / 'covers'

_LAST_CUTOUT_NOTE = ''


def last_cutout_note() -> str:
    return _LAST_CUTOUT_NOTE


def _str(name: str, default: str = '') -> str:
    return (os.getenv(name) or default).strip()


def _int(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(float(_str(name, str(default))))
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


def _float(name: str, default: float, low: float = 0.0, high: float = 1.0) -> float:
    try:
        value = float(_str(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


def provider() -> str:
    raw = _str('IMAGE_PROVIDER').lower()
    if raw in {'local_comfyui', 'comfyui', 'local'}:
        return 'local_comfyui'
    if raw in {'seedream', 'ark', 'cloud'}:
        return 'seedream'
    if raw in {'none', 'off', 'disabled', '0', 'false'}:
        return 'none'
    if _str('ARK_API_KEY') and _str('ARK_API_KEY') != 'your_volcengine_ark_api_key':
        return 'seedream'
    if _str('COMFYUI_URL'):
        return 'local_comfyui'
    return 'none'


def image_enabled() -> bool:
    return provider() != 'none'


def asset_limit() -> int:
    return _int('IMAGE_ASSET_LIMIT', 0, 0, 100)


def cg_asset_limit() -> int:
    return _int('CG_ASSET_LIMIT', 1, 0, 12)


def character_size() -> tuple[int, int]:
    """本地 SD1.5 原生构图分辨率（2:3）。"""
    return (
        _int('COMFYUI_CHARACTER_WIDTH', 512, 256, 1536),
        _int('COMFYUI_CHARACTER_HEIGHT', 768, 256, 1536),
    )


def character_delivery_size() -> tuple[int, int]:
    """本地 Hires Fix 后交付分辨率（2:3，供质检与高清阅读）。"""
    return (
        _int('COMFYUI_CHARACTER_DELIVERY_WIDTH', 1024, 512, 2048),
        _int('COMFYUI_CHARACTER_DELIVERY_HEIGHT', 1536, 768, 3072),
    )


def scene_size() -> tuple[int, int]:
    return (
        _int('COMFYUI_SCENE_WIDTH', 1216, 256, 1536),
        _int('COMFYUI_SCENE_HEIGHT', 704, 256, 1024),
    )


def _parse_size(text: str, fallback: tuple[int, int]) -> tuple[int, int]:
    try:
        w, h = str(text).lower().split('x', 1)
        return int(w), int(h)
    except (ValueError, TypeError):
        return fallback


def size_for(kind: str) -> tuple[int, int]:
    if provider() != 'local_comfyui':
        default_px = {'character': (1664, 2496), 'cover': (1440, 2560), 'cg': (2560, 1440)}.get(kind, (2560, 1440))
        return _parse_size(seedream_size(kind), default_px)
    if kind == 'character':
        return character_delivery_size()
    if kind == 'cover':
        return (512, 768)
    return scene_size()


def seedream_size(kind: str) -> str:
    """Seedream 明确像素尺寸；通用 SEEDREAM_SIZE 仅在写成 WxH 时作为覆盖。"""
    per_kind = {
        'character': _str('SEEDREAM_CHARACTER_SIZE', '1664x2496'),
        'cover': _str('SEEDREAM_COVER_SIZE', '1440x2560'),
        'cg': _str('SEEDREAM_CG_SIZE', '2560x1440'),
        'scene': _str('SEEDREAM_SCENE_SIZE', '2560x1440'),
        'background': _str('SEEDREAM_SCENE_SIZE', '2560x1440'),
    }.get(kind, _str('SEEDREAM_SCENE_SIZE', '2560x1440'))
    generic = _str('SEEDREAM_SIZE')
    if generic and 'x' in generic.lower():
        return generic
    return per_kind


STYLE_SUFFIX_DEFAULT = 'high detail'
NEGATIVE_BASE = (
    'low quality, worst quality, lowres, jpeg artifacts, blurry, extra fingers, missing fingers, '
    'bad hands, deformed anatomy, text, watermark, signature, username, logo'
)


def comfyui_url() -> str:
    return _str('COMFYUI_URL', 'http://127.0.0.1:8188').rstrip('/')


def comfyui_checkpoint() -> str:
    return _str('COMFYUI_CHECKPOINT', 'Counterfeit-V3.0_fix_fp16.safetensors')


def _http_json(url: str, payload: dict | None = None, timeout: float = 30.0):
    data = None if payload is None else json.dumps(payload).encode('utf-8')
    headers = {'Content-Type': 'application/json'} if data else {}
    request = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read().decode('utf-8', 'replace')
    return json.loads(body) if body else {}


def comfyui_checkpoints() -> list[str]:
    info = _http_json(f'{comfyui_url()}/object_info/CheckpointLoaderSimple', timeout=15)
    node = info.get('CheckpointLoaderSimple') or {}
    try:
        names = node['input']['required']['ckpt_name'][0]
    except (KeyError, IndexError, TypeError):
        return []
    return [str(name) for name in names]


def comfyui_serving() -> bool:
    try:
        _http_json(f'{comfyui_url()}/system_stats', timeout=3)
        return True
    except Exception:
        return False


def describe() -> dict:
    current = provider()
    info = {
        'provider': current, 'enabled': current != 'none', 'asset_limit': asset_limit(),
        'cg_asset_limit': cg_asset_limit(),
        'character_size': list(character_size() if current == 'local_comfyui' else (1024, 1536)),
        'character_delivery_size': list(character_delivery_size()),
        'scene_size': list(scene_size()),
        'seedream_sizes': {k: seedream_size(k) for k in ('character', 'scene', 'cg', 'cover')},
        'visual_templates': ['T1', 'T2', 'T3'],
    }
    try:
        from . import cutout
        info['cutout'] = cutout.describe()
    except Exception as exc:
        info['cutout'] = {'enabled': False, 'error': str(exc)[:120]}
    if current == 'local_comfyui':
        base = comfyui_url()
        info.update({'comfyui_url': base, 'checkpoint': comfyui_checkpoint()})
        try:
            info['online'] = comfyui_serving()
        except Exception:
            info['online'] = False
        if info.get('online'):
            try:
                names = comfyui_checkpoints()
                info['checkpoint_found'] = comfyui_checkpoint() in names
                info['checkpoints'] = names[:50]
            except Exception as exc:
                info['checkpoint_error'] = str(exc)[:200]
        else:
            info['hint'] = 'ComfyUI 未启动：请先运行 run_nvidia_gpu.bat，确认 http://127.0.0.1:8188 可打开'
    elif current == 'seedream':
        info['model'] = _str('SEEDREAM_MODEL')
        info['key_configured'] = bool(_str('ARK_API_KEY')) and _str('ARK_API_KEY') != 'your_volcengine_ark_api_key'
    else:
        info['hint'] = '图片生成已关闭：在 .env 中设置 IMAGE_PROVIDER=local_comfyui 或 seedream'
    return info


def _build_workflow(prompt: str, negative: str, width: int, height: int, seed: int,
                    delivery_size: tuple[int, int] | None = None) -> dict:
    """SD1.5 文生图工作流；character 默认追加 2x Latent Hires Fix（低重绘幅度保构图）。"""
    ksampler = {
        'steps': _int('COMFYUI_STEPS', 26, 1, 150),
        'cfg': _float('COMFYUI_CFG', 7.5, 1.0, 30.0),
        'sampler_name': _str('COMFYUI_SAMPLER', 'dpmpp_2m'),
        'scheduler': _str('COMFYUI_SCHEDULER', 'karras'),
        'denoise': 1.0,
        'model': ['1', 0], 'positive': ['2', 0], 'negative': ['3', 0], 'latent_image': ['4', 0],
    }
    decode_samples = ['5', 0]
    nodes = {
        '1': {'class_type': 'CheckpointLoaderSimple', 'inputs': {'ckpt_name': comfyui_checkpoint()}},
        '2': {'class_type': 'CLIPTextEncode', 'inputs': {'text': prompt, 'clip': ['1', 1]}},
        '3': {'class_type': 'CLIPTextEncode', 'inputs': {'text': negative, 'clip': ['1', 1]}},
        '4': {'class_type': 'EmptyLatentImage', 'inputs': {'width': width, 'height': height, 'batch_size': 1}},
        '5': {'class_type': 'KSampler', 'inputs': ksampler},
        '6': {'class_type': 'VAEDecode', 'inputs': {'samples': decode_samples, 'vae': ['1', 2]}},
        '7': {'class_type': 'SaveImage', 'inputs': {'images': ['6', 0], 'filename_prefix': 'storyforge'}},
    }
    if delivery_size and _str('COMFYUI_HIRES_FIX', '1').lower() not in {'0', 'false', 'off', 'no'}:
        dw, dh = delivery_size
        scale = max(1.0, min(dw / float(width), dh / float(height)))
        hires_inputs = dict(ksampler)
        hires_inputs.update({
            'steps': _int('COMFYUI_HIRES_STEPS', 18, 5, 80),
            'denoise': _float('COMFYUI_HIRES_DENOISE', 0.32, 0.15, 0.55),
            'latent_image': ['8', 0],
        })
        nodes['8'] = {'class_type': 'LatentUpscaleBy', 'inputs': {
            'upscale_method': _str('COMFYUI_HIRES_METHOD', 'nearest-exact'), 'scale_by': round(scale, 4),
            'samples': ['5', 0],
        }}
        nodes['9'] = {'class_type': 'KSampler', 'inputs': hires_inputs}
        nodes['6']['inputs']['samples'] = ['9', 0]
    return nodes


# --- COMFY_AND_SEED ---
def _generate_comfyui(prompt: str, kind: str, save_dir: Path, negative: str, seed: int | None,
                      style_locked: bool = False) -> str:
    base = comfyui_url()
    if not comfyui_serving():
        raise RuntimeError(f'连接不上 ComfyUI（{base}）：请先启动 run_nvidia_gpu.bat，并确认浏览器能打开该地址；修改 .env 后需重启 StoryForge')
    checkpoint = comfyui_checkpoint()
    names = comfyui_checkpoints()
    if names and checkpoint not in names:
        raise RuntimeError(f'ComfyUI 中找不到模型「{checkpoint}」。请把 .safetensors 放入 ComfyUI/models/checkpoints，并让 COMFYUI_CHECKPOINT 与文件名完全一致。当前可用：{", ".join(names[:8])}')

    width, height = character_size() if kind == 'character' else size_for(kind)
    seed = _int('COMFYUI_SEED', 0, -(2 ** 31), 2 ** 31 - 1) if seed is None else seed
    if seed <= 0:
        seed = uuid.uuid4().int % (2 ** 31)

    # 模板提示词已含完整画风段时，绝不再叠加 .env 里的 anime style suffix（防止 T2/T3 被拉成赛璐璐）。
    has_template_lock = style_locked or ('cut at hip' in prompt) or ('胯部' in prompt) or ('from top of head to hip' in prompt)
    style = '' if has_template_lock else _str('COMFYUI_STYLE_SUFFIX', STYLE_SUFFIX_DEFAULT)
    full_prompt = f'{prompt.strip()}, {style}' if style else prompt.strip()
    neg_extra = _str('COMFYUI_NEGATIVE_EXTRA')
    full_negative = ', '.join(dict.fromkeys(x.strip() for x in (neg_extra, negative.strip(), NEGATIVE_BASE) if x.strip()))

    delivery = character_delivery_size() if kind == 'character' else None
    workflow = _build_workflow(full_prompt, full_negative, width, height, seed, delivery_size=delivery)
    try:
        submitted = _http_json(f'{base}/prompt', {'prompt': workflow, 'client_id': 'storyforge'}, timeout=60)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode('utf-8', 'replace')[:400]
        raise RuntimeError(f'ComfyUI 拒绝了该工作流（HTTP {exc.code}）：{body}') from exc
    problems = submitted.get('node_errors') or {}
    if problems:
        raise RuntimeError(f'ComfyUI 工作流节点报错：{json.dumps(problems, ensure_ascii=False)[:300]}')
    prompt_id = submitted.get('prompt_id')
    if not prompt_id:
        raise RuntimeError(f'ComfyUI 没有返回 prompt_id：{json.dumps(submitted, ensure_ascii=False)[:200]}')

    timeout = float(_int('COMFYUI_TIMEOUT', 600, 30, 3600))
    images = _wait_for_images(prompt_id, timeout)
    data = _download_comfyui_image(images[0])
    if len(data) < 1024:
        raise RuntimeError('ComfyUI 返回的图片数据异常（过小）')

    save_dir.mkdir(parents=True, exist_ok=True)
    filename = f'{uuid.uuid4().hex}.png'
    (save_dir / filename).write_bytes(data)
    return f'/uploads/{save_dir.name}/{filename}'


def _wait_for_images(prompt_id: str, timeout: float) -> list[dict]:
    base = comfyui_url()
    deadline = time.time() + timeout
    delay = 1.0
    while time.time() < deadline:
        try:
            history = _http_json(f'{base}/history/{prompt_id}', timeout=20)
        except urllib.error.URLError as exc:
            raise RuntimeError(f'无法连接 ComfyUI（{base}）：{exc}') from exc
        entry = history.get(prompt_id)
        if entry:
            status = entry.get('status') or {}
            if status.get('status_str') == 'error':
                detail = ''
                for message in status.get('messages') or []:
                    if isinstance(message, list) and len(message) > 1 and isinstance(message[1], dict):
                        detail = json.dumps(message[1], ensure_ascii=False)[:300]
                raise RuntimeError(f'ComfyUI 执行失败：{detail or "未知错误"}')
            images: list[dict] = []
            for output in (entry.get('outputs') or {}).values():
                for image in output.get('images') or []:
                    if image.get('type', 'output') == 'output':
                        images.append(image)
            if images:
                return images
            if status.get('completed'):
                raise RuntimeError('ComfyUI 执行完成但没有返回图片，请检查工作流')
        time.sleep(delay)
        delay = min(2.0, delay + 0.3)
    raise RuntimeError(f'ComfyUI 生成超时（{int(timeout)} 秒）。可降低分辨率或调大 COMFYUI_TIMEOUT')


def _download_comfyui_image(image: dict) -> bytes:
    query = urllib.parse.urlencode({
        'filename': image.get('filename', ''),
        'subfolder': image.get('subfolder', ''),
        'type': image.get('type', 'output'),
    })
    with urllib.request.urlopen(f'{comfyui_url()}/view?{query}', timeout=120) as response:
        return response.read()


def _image_target_ratio(kind: str) -> float | None:
    return {'character': 2.0 / 3.0, 'scene': 16.0 / 9.0, 'background': 16.0 / 9.0,
            'cg': 16.0 / 9.0, 'cover': 9.0 / 16.0}.get(kind)


def _enforce_aspect(path: Path, kind: str) -> None:
    """比例偏差超过 2% 时中心裁切（绝不拉伸；人物优先保留头顶与胯部纵向构图）。"""
    target = _image_target_ratio(kind)
    if not target:
        return
    try:
        from PIL import Image
        with Image.open(path) as im:
            w, h = im.size
            current = w / float(h)
            if abs(current - target) / target <= 0.02:
                return
            if current > target:
                new_w = max(1, int(round(h * target)))
                left = max(0, (w - new_w) // 2)
                box = (left, 0, left + new_w, h)
            else:
                new_h = max(1, int(round(w / target)))
                # 竖幅人物顶部少裁，避免切头；横向背景居中略偏上。
                bias = 0.08 if kind == 'character' else 0.45
                top = max(0, int(round((h - new_h) * bias)))
                box = (0, top, w, top + new_h)
            cropped = im.crop(box)
            if cropped.mode not in ('RGB', 'RGBA'):
                cropped = cropped.convert('RGBA' if 'transparency' in im.info else 'RGB')
            cropped.save(path, format='PNG')
    except Exception:
        # PIL 不可用时保持原图；提示词比例约束仍然生效。
        return


def _has_real_alpha(path: Path) -> bool:
    try:
        from PIL import Image
        with Image.open(path) as im:
            if im.mode != 'RGBA' and not (im.mode == 'P' and 'transparency' in im.info):
                return False
            rgba = im.convert('RGBA')
            alpha = rgba.getchannel('A')
            lo, hi = alpha.getextrema()
            if lo >= 245 or hi < 250:
                return False
            # 抽样统计透明像素比例，避免仅 1px 噪点误判为原生透明底。
            hist = alpha.histogram()
            transparent_px = sum(hist[:200])
            total = max(1, rgba.size[0] * rgba.size[1])
            return transparent_px / total > 0.01
    except Exception:
        return False


def _generate_seedream(prompt: str, kind: str, save_dir: Path, transparent: bool,
                       negative_prompt: str = '', image_ref: str | None = None, *,
                       test_once: bool = False) -> tuple[str, bool]:
    """返回 (url, 是否已按原生透明请求成功生成)。禁止项附加到 prompt 末尾 Avoid 段。"""
    key = _str('ARK_API_KEY')
    if not key or key == 'your_volcengine_ark_api_key':
        raise RuntimeError('未配置 ARK_API_KEY，无法使用 Seedream 云端图片服务')
    try:
        from openai import OpenAI
    except ImportError:
        raise RuntimeError('缺少 openai 依赖，请运行 pip install openai')

    timeout_sec = _int('SEEDREAM_TIMEOUT', 300, 30, 1200)
    client = OpenAI(api_key=key, base_url=_str('ARK_BASE_URL', 'https://ark.cn-beijing.volces.com/api/v3'),
                    timeout=timeout_sec, max_retries=0)
    model = _str('SEEDREAM_MODEL', 'doubao-seedream-4-0-250828')
    watermark = _str('SEEDREAM_WATERMARK', 'false').lower() in {'1', 'true', 'yes', 'on'}

    final_prompt = prompt.strip()
    if negative_prompt and '【禁止】' not in final_prompt and '[AVOID]' not in final_prompt:
        # 模板骨架自带【禁止】段时不重复堆砌；自定义测试提示词则补一段短 Avoid。
        compact_neg = ', '.join(negative_prompt.split(', ')[:30])
        final_prompt += f"\n\nAvoid（以下元素禁止出现在画面中）：{compact_neg}。"

    alpha_mode = _str('SEEDREAM_ALPHA', 'auto').lower()
    use_transparent = bool(transparent and kind == 'character' and alpha_mode not in {'off', '0', 'false', 'no'})
    if kind == 'character' and not use_transparent and '透明背景' not in final_prompt:
        # 无法使用原生透明底时给纯色中灰底，方便 rembg 抠图且与浅发/深衣均有明度差。
        final_prompt += "\n背景：纯色均匀的中性灰背景（RGB 约 150,150,150），无环境、无地面、无投影、无渐变。"

    req_size = seedream_size(kind)
    candidates: list[tuple[str, bool]] = []
    if use_transparent:
        candidates.append((req_size, True))
    candidates.append((req_size, False))
    if req_size != '2K':
        candidates.append(('2K', False))

    if test_once:
        # Preserve the raw 2K response and never retry with an opaque background.
        candidates = [('2K', True)]
    last_exc: Exception | None = None
    result = None
    used_size, used_alpha = req_size, False
    for cand_size, cand_alpha in candidates:
        extra = {'watermark': watermark, 'output_format': 'png'}
        if image_ref:
            extra['image'] = image_ref
        if cand_alpha:
            extra['background'] = 'transparent'
        try:
            result = client.images.generate(
                model=model, prompt=final_prompt, size=cand_size,
                response_format='url', extra_body=extra,
            )
            used_size, used_alpha = cand_size, cand_alpha
            break
        except Exception as exc:
            if test_once:
                raise
            last_exc = exc
            msg = str(exc).lower()
            # 参数错误才降级重试；余额、鉴权、限流等直接抛出明确错误。
            param_related = any(w in msg for w in ('background', 'transparent', 'size', 'invalid', 'parameter', 'param', '400', 'bad request'))
            if not param_related:
                raise
    if result is None:
        raise RuntimeError(f'Seedream 请求失败：{str(last_exc)[:260]}') from last_exc

    image_url = result.data[0].url
    request = urllib.request.Request(image_url, headers={'User-Agent': 'StoryForge/1.0'})
    data = urllib.request.urlopen(request, timeout=90).read()
    save_dir.mkdir(parents=True, exist_ok=True)
    filename = f'{uuid.uuid4().hex}.png'
    target = save_dir / filename
    target.write_bytes(data)
    if not test_once and (used_size == '2K' or kind in {'character', 'scene', 'background', 'cg'}):
        _enforce_aspect(target, kind)
    native_alpha_ok = used_alpha and _has_real_alpha(target)
    return f'/uploads/{save_dir.name}/{filename}', native_alpha_ok


def _resolve_reference_path(reference: str | Path) -> tuple[Path | None, str]:
    """把 /uploads/... URL 或本地路径解析为本地文件，并生成可传给云端的引用值。"""
    import base64
    import mimetypes
    raw = str(reference or '').strip()
    if raw.startswith('data:image/'):
        return None, raw
    candidates = []
    p = Path(raw)
    if p.is_absolute():
        candidates.append(p)
    rel = raw.lstrip('/')
    if rel.startswith('uploads/'):
        candidates.extend([BASE / rel, BASE_DIR / rel])
    candidates.append(Path.cwd() / rel)
    for c in candidates:
        try:
            if c.is_file():
                mime = mimetypes.guess_type(str(c))[0] or 'image/png'
                b64 = base64.b64encode(c.read_bytes()).decode('ascii')
                return c.resolve(), f'data:{mime};base64,{b64}'
        except OSError:
            continue
    if raw.startswith(('http://', 'https://')):
        return None, raw
    raise FileNotFoundError(f'参考母版图片不存在或不可读取：{raw[:120]}')


def _upload_to_comfyui(path: Path) -> str:
    import httpx
    url = f'{comfyui_url()}/upload/image'
    with open(path, 'rb') as fh:
        resp = httpx.post(url, files={'image': (path.name, fh, 'image/png')},
                          data={'overwrite': 'true', 'type': 'input'}, timeout=60.0)
    resp.raise_for_status()
    data = resp.json() or {}
    name = data.get('name') or path.name
    sub = str(data.get('subfolder') or '').strip('/')
    return f'{sub}/{name}' if sub else str(name)


def _generate_comfyui_img2img(prompt: str, negative: str, ref_path: Path, save_dir: Path,
                              denoise: float) -> str:
    base = comfyui_url()
    if not comfyui_serving():
        raise RuntimeError(f'连接不上 ComfyUI（{base}），无法基于角色母版做 img2img 改图')
    uploaded = _upload_to_comfyui(ref_path)
    seed = uuid.uuid4().int % (2 ** 31)
    steps = _int('COMFYUI_STEPS', 26, 1, 150)
    workflow = {
        '1': {'class_type': 'CheckpointLoaderSimple', 'inputs': {'ckpt_name': comfyui_checkpoint()}},
        '2': {'class_type': 'CLIPTextEncode', 'inputs': {'text': prompt, 'clip': ['1', 1]}},
        '3': {'class_type': 'CLIPTextEncode', 'inputs': {'text': (negative + ', ' + NEGATIVE_BASE).strip(', '), 'clip': ['1', 1]}},
        '4': {'class_type': 'LoadImage', 'inputs': {'image': uploaded}},
        '8': {'class_type': 'VAEEncode', 'inputs': {'pixels': ['4', 0], 'vae': ['1', 2]}},
        '5': {'class_type': 'KSampler', 'inputs': {
            'steps': steps, 'cfg': _float('COMFYUI_CFG', 7.5, 1.0, 30.0),
            'sampler_name': _str('COMFYUI_SAMPLER', 'dpmpp_2m'),
            'scheduler': _str('COMFYUI_SCHEDULER', 'karras'),
            'denoise': max(0.15, min(0.85, float(denoise))),
            'seed': seed, 'model': ['1', 0], 'positive': ['2', 0], 'negative': ['3', 0],
            'latent_image': ['8', 0],
        }},
        '6': {'class_type': 'VAEDecode', 'inputs': {'samples': ['5', 0], 'vae': ['1', 2]}},
        '7': {'class_type': 'SaveImage', 'inputs': {'images': ['6', 0], 'filename_prefix': 'storyforge_expr'}},
    }
    try:
        submitted = _http_json(f'{base}/prompt', {'prompt': workflow, 'client_id': 'storyforge'}, timeout=60)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode('utf-8', 'replace')[:400]
        raise RuntimeError(f'ComfyUI 拒绝了母版改图工作流（HTTP {exc.code}）：{body}') from exc
    problems = submitted.get('node_errors') or {}
    if problems:
        raise RuntimeError(f'ComfyUI 母版改图节点报错：{json.dumps(problems, ensure_ascii=False)[:300]}')
    prompt_id = submitted.get('prompt_id')
    if not prompt_id:
        raise RuntimeError('ComfyUI 母版改图未返回 prompt_id')
    images = _wait_for_images(prompt_id, float(_int('COMFYUI_TIMEOUT', 600, 30, 3600)))
    data = _download_comfyui_image(images[0])
    save_dir.mkdir(parents=True, exist_ok=True)
    target = save_dir / f'{uuid.uuid4().hex}.png'
    target.write_bytes(data)
    _enforce_aspect(target, 'character')
    return f'/uploads/{save_dir.name}/{target.name}'


def edit_image(prompt: str, reference_image: str | Path, kind: str = 'character', *,
               transparent: bool = True, negative_prompt: str = '',
               template_id: str = '', denoise: float | None = None) -> str:
    """基于已有角色母版图片做参考图编辑（Seedream image 参数 / ComfyUI img2img）。"""
    global _LAST_CUTOUT_NOTE
    _LAST_CUTOUT_NOTE = ''
    if not prompt or not prompt.strip():
        raise ValueError('母版改图提示词为空')
    current = provider()
    if current == 'none':
        return ''
    folder_kind = 'scene' if kind in {'scene', 'background', 'cg'} else kind
    target = ASSET_DIR
    ref_path, cloud_ref = _resolve_reference_path(reference_image)

    if current == 'local_comfyui':
        if ref_path is None:
            raise RuntimeError('本地 ComfyUI img2img 需要可读取的本地母版文件')
        # 调用方已通过 finalize_prompt 注入画风与裁切锁；此处只做干净拼接
        pos = prompt.strip()
        neg = negative_prompt
        d = float(denoise) if denoise is not None else _float('EXPRESSION_EDIT_DENOISE', 0.4, 0.15, 0.85)
        url = _generate_comfyui_img2img(pos, neg, ref_path, target, d)
        out_path = target / url.rsplit('/', 1)[-1]
        if kind == 'character' and not _has_real_alpha(out_path):
            _LAST_CUTOUT_NOTE = _apply_cutout(url)
        return url

    url, native_alpha = _generate_seedream(
        prompt.strip(), folder_kind, target, transparent, negative_prompt, image_ref=cloud_ref)
    if kind == 'character' and url and not native_alpha:
        _LAST_CUTOUT_NOTE = _apply_cutout(url)
    return url


def generate_image(prompt: str, kind: str = 'scene', *, transparent: bool = False,
                   negative_prompt: str = '', save_dir: Path | None = None,
                   seed: int | None = None, template_id: str = '') -> str:
    """生成一张图片并返回素材库 URL；kind 支持 character | scene | cg | cover。"""
    global _LAST_CUTOUT_NOTE
    _LAST_CUTOUT_NOTE = ''
    if not prompt or not prompt.strip():
        raise RuntimeError('图片提示词为空')
    current = provider()
    if current == 'none':
        return ''
    folder_kind = 'scene' if kind in {'scene', 'background', 'cg'} else kind
    target = Path(save_dir) if save_dir else (COVER_DIR if folder_kind == 'cover' else ASSET_DIR)
    native_alpha = False
    if current == 'local_comfyui':
        url = _generate_comfyui(prompt, 'scene' if kind in {'scene', 'background'} else kind, target,
                                negative_prompt, seed, style_locked=bool(template_id))
    else:
        url, native_alpha = _generate_seedream(prompt, folder_kind if folder_kind == 'cg' else kind,
                                               target, transparent, negative_prompt)
    if kind == 'character' and url and not native_alpha:
        _LAST_CUTOUT_NOTE = _apply_cutout(url)
    return url


def _apply_cutout(url: str) -> str:
    """人物立绘就地抠成透明 PNG；已带原生 Alpha 的立绘直接保留。"""
    rel = url.lstrip('/')
    path = next((p for p in (BASE / rel, BASE_DIR / rel) if p.exists()), None)
    if path is None:
        return '抠图跳过：图片文件不存在'
    if _has_real_alpha(path):
        return ''
    try:
        from .cutout import cutout_file, last_error
    except Exception as exc:
        return f'抠图模块不可用：{str(exc)[:120]}'
    if cutout_file(path):
        return ''
    return f'抠图未生效（保留原图背景）：{last_error()}'


def default_negative(kind: str, template_id: str = 'T1', prompt: str = '') -> str:
    from . import visual_templates
    if kind == 'cover':
        return 'text, letters, signature, watermark, logo, low quality, blurry, frame border'
    return visual_templates.negative_for(kind, template_id, prompt=prompt)


def build_prompt(kind: str, prompt: str, template_id: str = '') -> str:
    """统一出图入口前的模板硬约束封装（不再强制 full body）。"""
    from . import visual_templates
    tid = template_id or visual_templates.choose_template({'art_style': ''}, sample_text=prompt)[0]
    pos, _neg = visual_templates.finalize_prompt(kind, prompt, tid, provider=provider())
    return pos
