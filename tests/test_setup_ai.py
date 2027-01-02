import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from PIL import Image
from dotenv import dotenv_values
import setup_ai as app


class SetupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        Path('backend').mkdir()
        app.ENV.write_text('OTHER=keep\nDEEPSEEK_API_KEY=existing\n')
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        with patch('sys.stdin.isatty', return_value=True), patch('getpass.getpass', return_value='dummy') as prompt:
            app.configure()
            prompt.assert_called_once()

    def test_config(self):
        config = dotenv_values(app.ENV)
        self.assertEqual(config['OTHER'], 'keep')
        self.assertEqual(config['DEEPSEEK_API_KEY'], 'existing')
        self.assertEqual(app.ENV.stat().st_mode & 0o777, 0o600)

    def test_timeout(self):
        fn = Mock(side_effect=TimeoutError('sensitive'))
        app.check('ARK', fn)
        app.check('ARK', fn)
        fn.assert_called_once()
        self.assertNotIn('sensitive', (app.STATE/'ARK.txt').read_text())

    @patch('httpx.post')
    @patch('httpx.get')
    def test_text(self, get, post):
        get.return_value.raise_for_status.return_value.json.return_value = {'data':[{'id':'deepseek-chat'}]}
        post.return_value.raise_for_status.return_value.json.return_value = {
            'choices':[{'message':{'content':'{"ok":true}'}}]}
        self.assertIn('成功', app.text_test())
        self.assertEqual(post.call_args.kwargs['json']['model'], 'deepseek-chat')

    @patch('subprocess.run')
    @patch('urllib.request.urlopen')
    @patch('openai.OpenAI')
    def test_png(self, client, download, launch):
        image = Image.new('RGBA', (2048,2048))
        image.paste('red', (100,100,1000,1000))
        buf = io.BytesIO()
        image.save(buf, 'PNG')
        download.return_value.read.return_value = buf.getvalue()
        generate = client.return_value.images.generate
        generate.return_value.data = [Mock(url='https://example.invalid/test.png')]
        self.assertIn('验证通过', app.image_test())
        generate.assert_called_once()
        self.assertEqual(generate.call_args.kwargs['size'], '2K')
        self.assertEqual(generate.call_args.kwargs['extra_body'],
                         dict(watermark=True, background='transparent', output_format='png'))
        generate.reset_mock()
        generate.side_effect = ValueError('bad request')
        with self.assertRaises(ValueError):
            app.image_test()
        generate.assert_called_once()
