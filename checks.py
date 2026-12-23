import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

import flow
import i2v
from offline import SAMPLE


class Tests(unittest.TestCase):
    def test_project(self):
        self.assertEqual(flow.project(flow.HOME+'project/ab-1'), '/project/ab-1')
        for url in (flow.HOME, flow.HOME+'project/abc/chat', 'https://flow.google.com.other/project/1',
                    'http://flow.google.com/project/1', flow.HOME+'project/1?x=3', flow.HOME+'project/1#x'):
            with self.assertRaises(ValueError):
                flow.project(url)

    def test_navigation(self):
        with self.assertRaises(ValueError):
            flow.guard(MagicMock(url=flow.HOME+'project/other'), '/project/id')

    def test_existing(self):
        box = MagicMock()
        box.evaluate.return_value = 'old'
        with self.assertRaises(ValueError):
            flow.empty(box)

    def test_image_path(self):
        for n in ('../flow.py', 'C:\\private.png', 'a/b.png', '..', 'CON.png', 'a.png:stream', None, 'missing.png'):
            with self.subTest(n=n), self.assertRaises(ValueError):
                i2v.asset(n)

    def test_single(self):
        for end in ('', None):
            frames, _ = i2v.validate(dict(SAMPLE, end=end))
            self.assertEqual([f.name for f in frames], ['start.png'])

    def test_pair(self):
        frames, _ = i2v.validate(SAMPLE)
        self.assertEqual([f.name for f in frames], ['start.png','end.png'])
        self.assertNotEqual(frames[0].digest, frames[1].digest)

    def test_missing_start(self):
        with self.assertRaises(ValueError):
            i2v.validate(dict(SAMPLE, start=''))

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, '重复'):
            i2v.validate(dict(SAMPLE, end='start.png'))

    def test_prompt(self):
        for s in (' ', ' /animate', 'x'*4001, None, 'a\0b'):
            with self.assertRaises(ValueError):
                i2v.validate(dict(SAMPLE, prompt=s))
        self.assertEqual(i2v.validate(dict(SAMPLE, prompt=' A\r\n中 '))[1], 'A\n中')

    def test_live_refused(self):
        page = MagicMock(url=flow.HOME+'project/offline')
        with self.assertRaisesRegex(ValueError, '本地'):
            i2v.prepare(page, SAMPLE)
        page.get_by_role.assert_not_called()

    def test_click_deny(self):
        page = MagicMock(url=i2v.MOCK)
        for name in ('开始生成', '生成', 'Generate', '开始 ', '提交'):
            with self.assertRaises(ValueError):
                i2v.click(page, name)
        page.get_by_role.assert_not_called()

    def test_legacy_upload_switch(self):
        proc = subprocess.run([sys.executable, str(flow.BASE/'flow.py'), 'draft', '--upload'],
                              capture_output=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b'--upload', proc.stderr)

    def test_bad_files(self):
        with tempfile.TemporaryDirectory() as d, patch.object(i2v, 'INPUTS', Path(d)):
            f = Path(d)/'test.png'
            for data in (b'', b'\x89PNG\r\n\x1a\ntruncated', (flow.BASE/'inputs'/'start.png').read_bytes()[:100]):
                f.write_bytes(data)
                with self.assertRaises(ValueError):
                    i2v.asset(f.name)
            Image.new('RGB',(12,12)).save(f, format='JPEG')
            with self.assertRaises(ValueError):
                i2v.asset(f.name)
            with f.open('wb') as out:
                out.truncate(i2v.LIMIT+1)
            with self.assertRaisesRegex(ValueError, '20 MiB'):
                i2v.asset(f.name)

    def test_supported_formats(self):
        with tempfile.TemporaryDirectory() as d, patch.object(i2v, 'INPUTS', Path(d)):
            for ext in ('png','jpeg','jpg','webp'):
                f = Path(d)/('示例.'+ext)
                Image.new('RGB',(24,16)).save(f)
                self.assertEqual(i2v.asset(f.name).size,(24,16))

    def test_animation_refused(self):
        with tempfile.TemporaryDirectory() as d, patch.object(i2v, 'INPUTS', Path(d)):
            f = Path(d)/'test.png'
            Image.new('RGB',(20,20)).save(f,save_all=True,append_images=[Image.new('RGB',(20,20),'red')])
            with self.assertRaisesRegex(ValueError,'静态'):
                i2v.asset(f.name)


if __name__ == '__main__':
    unittest.main(verbosity=2)
