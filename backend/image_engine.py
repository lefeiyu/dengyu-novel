"""StoryForge 图片引擎适配层 (v12.2)

把「美术提示词」转换成具体图片服务的调用，并统一返回可直接放进素材库的
本地 URL。支持三种 provider：

  local_comfyui : 本机 ComfyUI 服务（默认，免费，SD1.5 动漫模型）
  seedream      : 火山方舟 ARK / Seedream 云端接口（付费，可选）
  none          : 关闭图片生成

所有配置只从 .env / 环境变量读取，任何 Key 都不会发给浏览器。
只依赖标准库，不需要额外 pip 包。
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

BASE = Path(__file__).resolve().parent
try:
    from dotenv import load_dotenv
    load_dotenv(BASE / '.env')
except ImportError:
    pass

BASE = Path(os.environ.get("STORYFORGE_DATA", BASE)).resolve()
ASSET_DIR = BASE / 'uploads' / 'ai_assets'
COVER_DIR = BASE / 'uploads' / 'covers'

_LAST_CUTOUT_NOTE = ''


def last_cutout_note() -> str:
    return _LAST_CUTOUT_NOTE


# --------------------------------------------------------------------------
# 配置读取
# --------------------------------------------------------------------------
def _str(name: str, default: str = '') -> str:
    return (os.getenv(name) or default).strip()


def _int(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(float(_str(name, str(default))))
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))


def _float(name: str, default: float) -> float:
    try:
        return float(_str(name, str(default)))
    except (TypeError, ValueError):
        return default


def provider() -> str:
    """当前图片引擎。IMAGE_PROVIDER 未填时按是否有 ARK Key 自动判断。"""
    raw = _str('IMAGE_PROVIDER').lower()
    if raw in {'local_comfyui', 'comfyui', 'local'}:
        return 'local_comfyui'
    if raw in {'seedream', 'ark', 'cloud'}:
        return 'seedream'
    if raw in {'none', 'off', 'disabled', '0', 'false'}:
        return 'none'
    # 未显式配置：有 ARK Key 用云端，否则看本机 ComfyUI 是否配置了地址
    if _str('ARK_API_KEY') and _str('ARK_API_KEY') != 'your_volcengine_ark_api_key':
        return 'seedream'
    if _str('COMFYUI_URL'):
        return 'local_comfyui'
    return 'none'


def image_enabled() -> bool:
    return provider() != 'none'


def asset_limit() -> int:
    """每类素材（角色 / 场景）最多生成多少张；0 表示不限制。"""
    return _int('IMAGE_ASSET_LIMIT', 0, 0, 100)


def character_size() -> tuple[int, int]:
    return (
        _int('COMFYUI_CHARACTER_WIDTH', 512, 256, 1536),
        _int('COMFYUI_CHARACTER_HEIGHT', 768, 256, 1536),
    )


def scene_size() -> tuple[int, int]:
    return (
        _int('COMFYUI_SCENE_WIDTH', 768, 256, 1536),
        _int('COMFYUI_SCENE_HEIGHT', 432, 256, 1536),
    )


def size_for(kind: str) -> tuple[int, int]:
    if kind == 'character':
        return character_size()
    if kind == 'cover':
        return (512, 768)
    return scene_size()


STYLE_SUFFIX_DEFAULT = 'masterpiece, best quality, anime illustration, clean lineart, soft cel shading'
NEGATIVE_BASE = (
    'low quality, worst quality, jpeg artifacts, blurry, extra fingers, missing fingers, '
    'bad hands, deformed anatomy, text, watermark, signature, username, logo, worst quality'
)


# --------------------------------------------------------------------------
# ComfyUI 客户端
# --------------------------------------------------------------------------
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
    """读取 ComfyUI 当前可见的 checkpoint 列表。"""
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
    """给前端 / 调试接口用的引擎状态。"""
    current = provider()
    info = {
        'provider': current,
        'enabled': current != 'none',
        'asset_limit': asset_limit(),
        'character_size': list(character_size()),
        'scene_size': list(scene_size()),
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
        info['hint'] = '图片生成已关闭：在 .env 中设置 IMAGE_PROVIDER=local_comfyui'
    return info


def _build_workflow(prompt: str, negative: str, width: int, height: int, seed: int) -> dict:
    """SD1.5 文生图基础工作流（ComfyUI API 格式）。"""
    return {
        '1': {'class_type': 'CheckpointLoaderSimple', 'inputs': {'ckpt_name': comfyui_checkpoint()}},
        '2': {'class_type': 'CLIPTextEncode', 'inputs': {'text': prompt, 'clip': ['1', 1]}},
        '3': {'class_type': 'CLIPTextEncode', 'inputs': {'text': negative, 'clip': ['1', 1]}},
        '4': {'class_type': 'EmptyLatentImage', 'inputs': {'width': width, 'height': height, 'batch_size': 1}},
        '5': {'class_type': 'KSampler', 'inputs': {
            'seed': seed,
            'steps': _int('COMFYUI_STEPS', 26, 1, 150),
            'cfg': _float('COMFYUI_CFG', 7.5),
            'sampler_name': _str('COMFYUI_SAMPLER', 'dpmpp_2m'),
            'scheduler': _str('COMFYUI_SCHEDULER', 'karras'),
            'denoise': 1.0,
            'model': ['1', 0],
            'positive': ['2', 0],
            'negative': ['3', 0],
            'latent_image': ['4', 0],
        }},
        '6': {'class_type': 'VAEDecode', 'inputs': {'samples': ['5', 0], 'vae': ['1', 2]}},
        '7': {'class_type': 'SaveImage', 'inputs': {'images': ['6', 0], 'filename_prefix': 'storyforge'}},
    }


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


def _generate_comfyui(prompt: str, kind: str, save_dir: Path, negative: str, seed: int | None) -> str:
    base = comfyui_url()
    if not comfyui_serving():
        raise RuntimeError(f'连接不上 ComfyUI（{base}）：请先启动 run_nvidia_gpu.bat，并确认浏览器能打开该地址；修改 .env 后需重启 StoryForge')
    checkpoint = comfyui_checkpoint()
    names = comfyui_checkpoints()
    if names and checkpoint not in names:
        raise RuntimeError(f'ComfyUI 中找不到模型「{checkpoint}」。请把 .safetensors 放入 ComfyUI/models/checkpoints，并让 COMFYUI_CHECKPOINT 与文件名完全一致。当前可用：{", ".join(names[:8])}')

    width, height = size_for(kind)
    seed = _int('COMFYUI_SEED', 0, -(2 ** 31), 2 ** 31 - 1) if seed is None else seed
    if seed <= 0:
        seed = uuid.uuid4().int % (2 ** 31)

    style = _str('COMFYUI_STYLE_SUFFIX', STYLE_SUFFIX_DEFAULT)
    full_prompt = f'{prompt.strip()}, {style}' if style else prompt.strip()
    neg_extra = _str('COMFYUI_NEGATIVE_EXTRA')
    full_negative = ', '.join(x for x in [neg_extra, negative.strip(), NEGATIVE_BASE] if x)

    workflow = _build_workflow(full_prompt, full_negative, width, height, seed)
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
    folder = save_dir.name
    return f'/uploads/{folder}/{filename}'


# --------------------------------------------------------------------------
# Seedream 云端（保留原有能力，作为可选备用通道）
# --------------------------------------------------------------------------
def _generate_seedream(prompt: str, kind: str, save_dir: Path, transparent: bool) -> str:
    key = _str('ARK_API_KEY')
    if not key or key == 'your_volcengine_ark_api_key':
        raise RuntimeError('未配置 ARK_API_KEY，无法使用 Seedream 云端图片服务')
    try:
        from openai import OpenAI
    except ImportError:
        raise RuntimeError('缺少 openai 依赖，请运行 pip install openai')
    client = OpenAI(api_key=key, base_url=_str('ARK_BASE_URL', 'https://ark.cn-beijing.volces.com/api/v3'),
                    timeout=300, max_retries=1)
    model = _str('SEEDREAM_MODEL', 'doubao-seedream-4-0-250828')
    result = client.images.generate(
        model=model,
        prompt=prompt,
        size='2K',
        output_format='png',
        response_format='url',
        extra_body={'watermark': False, 'background': 'transparent' if transparent else 'opaque'},
    )
    image_url = result.data[0].url
    request = urllib.request.Request(image_url, headers={'User-Agent': 'StoryForge/1.0'})
    data = urllib.request.urlopen(request, timeout=90).read()
    save_dir.mkdir(parents=True, exist_ok=True)
    filename = f'{uuid.uuid4().hex}.png'
    (save_dir / filename).write_bytes(data)
    return f'/uploads/{save_dir.name}/{filename}'


# --------------------------------------------------------------------------
# 对外统一入口
# --------------------------------------------------------------------------
def generate_image(prompt: str, kind: str = 'scene', *, transparent: bool = False,
                   negative_prompt: str = '', save_dir: Path | None = None,
                   seed: int | None = None) -> str:
    """生成一张图片，返回素材库 URL；provider=none 时返回空字符串。

    kind: character | scene | cover
    character 会走本地抠图，输出带 Alpha 的透明 PNG。
    transparent: 仅云端 Seedream 生效（本地 SD1.5 靠抠图实现透明）。
    """
    global _LAST_CUTOUT_NOTE
    _LAST_CUTOUT_NOTE = ''
    if not prompt or not prompt.strip():
        raise RuntimeError('图片提示词为空')
    current = provider()
    if current == 'none':
        return ''
    target = Path(save_dir) if save_dir else (COVER_DIR if kind == 'cover' else ASSET_DIR)
    if current == 'local_comfyui':
        url = _generate_comfyui(prompt, kind, target, negative_prompt, seed)
    else:
        url = _generate_seedream(prompt, kind, target, transparent)
    if kind == 'character' and url:
        _LAST_CUTOUT_NOTE = _apply_cutout(url)
    return url


def _apply_cutout(url: str) -> str:
    """人物立绘就地抠成透明 PNG；失败只返回提示文本，不打断流程。"""
    try:
        from .cutout import cutout_file, last_error
    except Exception as exc:
        return f'抠图模块不可用：{str(exc)[:120]}'
    path = BASE / url.lstrip('/').replace('/', '\\')
    if not path.exists():
        return '抠图跳过：图片文件不存在'
    if cutout_file(path):
        return ''
    return f'抠图未生效（保留白底原图）：{last_error()}'


def default_negative(kind: str) -> str:
    if kind == 'character':
        return ('multiple people, cropped, out of frame, bad proportions, text, '
                'shadow, drop shadow, cast shadow, ground shadow, floor, background scenery')
    if kind == 'cover':
        return 'text, letters, signature, watermark, low quality, blurry'
    return 'people, character, person, text, logo, watermark, blurry, distorted perspective'


def build_prompt(kind: str, prompt: str) -> str:
    """给本地 SD1.5 补一条最基础的主体约束，避免模型画出多人 / 裁切。"""
    base = prompt.strip().rstrip(',')
    if kind == 'character':
        return f'{base}, solo, one character, full body, standing, plain white background, no shadow, isolated, centered'
    if kind == 'cover':
        return f'{base}, vertical composition, cinematic lighting, poster art, no text'
    return f'{base}, no humans, wide shot, visual novel background, cinematic composition'
