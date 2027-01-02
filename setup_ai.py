"""Local StoryForge setup. Never print credentials, SDK responses or signed URLs."""
import getpass
import warnings
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import webbrowser

import httpx
from dotenv import dotenv_values, set_key
from PIL import Image
import uvicorn

ENV = Path('backend/.env')
STATE = Path('private/ai-check')
CONFIG = {
    'DEEPSEEK_BASE_URL': 'https://api.deepseek.com',
    'DEEPSEEK_THINKING': 'disabled',
    'ARK_BASE_URL': 'https://ark.cn-beijing.volces.com/api/v3',
    'IMAGE_PROVIDER': 'seedream',
    'SEEDREAM_MODEL': 'doubao-seedream-5-5-261028',
    'SEEDREAM_WATERMARK': 'true',
    'SEEDREAM_ALPHA': 'auto',
}


def save(name, value):
    set_key(str(ENV), name, value, quote_mode='auto')
    ENV.chmod(0o600)
    os.environ[name] = value


def configure():
    if ENV.is_symlink() or not sys.stdin.isatty():
        raise SystemExit('请在本地终端运行，backend/.env 必须为普通文件。')
    ENV.touch(mode=0o600, exist_ok=True)
    ENV.chmod(0o600)
    old = dotenv_values(ENV, interpolate=False)
    for name in ('DEEPSEEK_API_KEY', 'ARK_API_KEY'):
        value = old.get(name) or ''
        if not value or value.startswith(('your_', 'sk-xxx')):
            with warnings.catch_warnings():
                warnings.simplefilter('error', getpass.GetPassWarning)
                value = getpass.getpass(f'粘贴 {name} 后回车（输入隐藏，直接回车跳过）：').strip()
            if value:
                if not value.isascii() or not value.isprintable() or ' ' in value:
                    raise SystemExit('密钥格式错误，请检查空格和特殊字符。')
                save(name, value)
        os.environ[name] = value
    for name, value in CONFIG.items():
        save(name, value)
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)


def text_test():
    headers = {'Authorization': 'Bearer ' + os.environ['DEEPSEEK_API_KEY']}
    base = CONFIG['DEEPSEEK_BASE_URL']
    models = httpx.get(base+'/models', headers=headers, timeout=15).raise_for_status()
    available = {m['id'] for m in models.json()['data']}
    model = next((m for m in ('deepseek-v4-flash', 'deepseek-flash', 'deepseek-chat',
                              'deepseek-v4-pro') if m in available), None)
    if not model:
        return '未找到项目兼容的可用模型，未发送生成请求'
    save('DEEPSEEK_MODEL', model)
    response = httpx.post(base+'/chat/completions', headers=headers, timeout=60, json={
        'model': model, 'messages': [{'role': 'user', 'content': '只返回 JSON 对象 {"ok":true}'}],
        'response_format': {'type': 'json_object'}, 'thinking': {'type': 'disabled'},
        'max_tokens': 64,
    }).raise_for_status()
    content = response.json()['choices'][0]['message']['content']
    if json.loads(content).get('ok') is not True:
        return '已返回内容，JSON 验证失败'
    return '文字生成成功 · '+model


def image_test():
    from backend.image_engine import _generate_seedream
    url, alpha = _generate_seedream('单个蓝色小灯笼，游戏道具插画，居中，透明背景，无文字',
                                     'character', STATE, True, test_once=True)
    path = STATE / Path(url).name
    with Image.open(path) as im:
        im.load()
        width, height = im.size
        valid = im.format == 'PNG' and max(width, height) >= 2000 and alpha
    if sys.platform == 'darwin':
        subprocess.run(['open', str(path)])
    return f'图片已保存 {path} · {width}×{height} · ' + (
        '透明 PNG 验证通过' if valid else '未通过 2K 透明 PNG 验证')


def check(name, fn, retry=False):
    if not os.environ.get(name+'_API_KEY'):
        print(name, '缺少密钥，已跳过')
        return
    marker = STATE / (name+'.txt')
    if marker.exists():
        print(name, '上次记录', marker.read_text())
        if not retry or input('重测可能再次收费，输入 YES 继续：') != 'YES':
            return
        marker.unlink()
    # Reserve before sending, including on timeout or interrupted downloads.
    try:
        with marker.open('x') as f:
            f.write('已尝试，结果未知，请先核对账单')
    except FileExistsError:
        return
    print(name, '开始单次测试…', flush=True)
    try:
        result = fn()
    except Exception as exc:
        status = getattr(exc, 'status_code', None) or getattr(getattr(exc, 'response', None), 'status_code', None)
        result = {400:'检查模型参数和透明背景支持', 401:'检查密钥', 402:'检查余额',
                  403:'检查模型权限', 404:'检查模型名称和开通状态', 429:'检查限流与额度'}.get(
                      status, '检查网络、响应或图片下载，重试前请核对账单')
        result = f'未通过 · {status or type(exc).__name__} · {result}'
    marker.write_text(result)
    print(name, result)


def serve():
    from run_storyforge import ROOT, prepare
    data = ROOT / 'private/storyforge'
    prepare(ROOT / 'storyforge_current', data)
    os.environ.update(STORYFORGE_DATA=str(data), STORYFORGE_DB=str(data/'storyforge.db'))
    with socket.socket() as sock:
        try:
            sock.bind(('127.0.0.1', int(os.getenv('PORT', '8792'))))
        except OSError:
            sock.bind(('127.0.0.1', 0))
        base = 'http://127.0.0.1:'+str(sock.getsockname()[1])
        server = uvicorn.Server(uvicorn.Config('backend.main:app', access_log=False))

        def launch():
            while not server.started:
                time.sleep(.1)
            for route in ('/', '/creator'):
                print(base+route, flush=True)
                webbrowser.open_new_tab(base+route)

        threading.Thread(target=launch, daemon=True).start()
        server.run(sockets=[sock])


if __name__ == '__main__':
    os.umask(0o077)
    configure()
    print('首次测试可能收费，最多一次文字、一张 2K 图片。后续默认跳过已尝试的测试。')
    check('DEEPSEEK', text_test, '--retry' in sys.argv)
    check('ARK', image_test, '--retry' in sys.argv)
    serve()
