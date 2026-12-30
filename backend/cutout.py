"""人物立绘自动抠图（v12.3）

把 SD1.5 生成的白底 / 纯色底人物图转成带 Alpha 通道的透明 PNG。
优先使用 rembg 的动漫专用模型 isnet-anime；不可用时退回 u2net。
抠图失败不会让任务失败，只保留原图并记录警告。

配置（.env）：
  CUTOUT_ENABLED=1            1 开启，0 关闭
  CUTOUT_MODEL=isnet-anime    动漫立绘推荐 isnet-anime；写实可用 u2net
  CUTOUT_ALPHA_MATTING=0      1 = 开启边缘细化（更慢，发丝更好）
"""
from __future__ import annotations

import io
import os
from pathlib import Path

_SESSION = None
_SESSION_MODEL = ''
_LAST_ERROR = ''


def _env(name: str, default: str = '') -> str:
    return (os.getenv(name) or default).strip()


def enabled() -> bool:
    return _env('CUTOUT_ENABLED', '1').lower() not in {'0', 'false', 'off', 'no'}


def model_name() -> str:
    return _env('CUTOUT_MODEL', 'isnet-anime') or 'isnet-anime'


def alpha_matting() -> bool:
    return _env('CUTOUT_ALPHA_MATTING', '0').lower() in {'1', 'true', 'on', 'yes'}


def last_error() -> str:
    return _LAST_ERROR


def _get_session():
    """按需创建并缓存 rembg 会话（首次会下载模型）。"""
    global _SESSION, _SESSION_MODEL, _LAST_ERROR
    name = model_name()
    if _SESSION is not None and _SESSION_MODEL == name:
        return _SESSION
    try:
        from rembg import new_session
    except ImportError as exc:
        _LAST_ERROR = f'未安装 rembg：{exc}'
        raise RuntimeError(_LAST_ERROR) from exc
    try:
        _SESSION = new_session(name)
        _SESSION_MODEL = name
        _LAST_ERROR = ''
    except Exception as exc:
        if name != 'u2net':
            # 动漫模型不可用时退回通用模型，尽量保证流程能继续。
            _SESSION = new_session('u2net')
            _SESSION_MODEL = 'u2net'
            _LAST_ERROR = f'{name} 不可用，已退回 u2net：{str(exc)[:160]}'
        else:
            _LAST_ERROR = f'{name} 加载失败：{str(exc)[:160]}'
            raise
    return _SESSION


def cutout_png_bytes(data: bytes) -> bytes:
    """输入 PNG 字节，返回带 Alpha 的 PNG 字节。失败抛异常。"""
    from rembg import remove

    session = _get_session()
    kwargs = {'session': session}
    if alpha_matting():
        kwargs.update({
            'alpha_matting': True,
            'alpha_matting_foreground_threshold': 240,
            'alpha_matting_background_threshold': 10,
            'alpha_matting_erode_size': 8,
        })
    try:
        result = remove(data, force_return_bytes=True, **kwargs)
    except TypeError:
        # 老版本 rembg 没有 force_return_bytes，退回 PIL 输出再编码。
        result = remove(data, **kwargs)
    if isinstance(result, bytes):
        return result
    buffer = io.BytesIO()
    result.save(buffer, format='PNG')
    return buffer.getvalue()


def cutout_file(path: Path) -> bool:
    """就地抠图。成功返回 True；失败返回 False 并写入 last_error，不抛异常。"""
    global _LAST_ERROR
    if not enabled():
        _LAST_ERROR = '抠图已关闭（CUTOUT_ENABLED=0）'
        return False
    try:
        original = Path(path).read_bytes()
        transparent = cutout_png_bytes(original)
        if len(transparent) < 512:
            _LAST_ERROR = '抠图结果异常（数据过小），已保留原图'
            return False
        Path(path).write_bytes(transparent)
        return True
    except Exception as exc:
        _LAST_ERROR = str(exc)[:200]
        return False


def describe() -> dict:
    info = {'enabled': enabled(), 'model': model_name(), 'alpha_matting': alpha_matting()}
    try:
        import rembg  # noqa: F401
        info['installed'] = True
    except Exception:
        info['installed'] = False
        info['hint'] = '未安装 rembg：pip install "rembg[cpu]" onnxruntime'
    if _LAST_ERROR:
        info['last_error'] = _LAST_ERROR
    return info
