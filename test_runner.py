"""Offline regression tests for safe public job manifests."""
import copy, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from PIL import Image
import hashlib
ROOT=Path(__file__).resolve().parent

class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        image=self.root/'sample.png'
        Image.new('RGB',(1920,1080),(10,20,30)).save(image)
        self.md5=hashlib.md5(image.read_bytes()).hexdigest()
        self.base={'name':'unit_demo','model':'Veo 3.1 - Lite','cap':10,'jobs':[{'id':'test1','duration':4,'price':10,'upscale_price':0,'frames':[{'path':'sample.png','md5':self.md5}],'prompt':'Test circle','out':'out.mp4'}]}
    def launch(self, alter=None, mode='check'):
        data=copy.deepcopy(self.base)
        if alter: alter(data)
        file=self.root/'jobs.json'
        file.write_text(json.dumps(data),encoding='utf8')
        return subprocess.run([sys.executable,'-B',str(ROOT/'runner.py'),str(file),mode],capture_output=True,timeout=30)
    def reject(self,f):
        self.assertNotEqual(self.launch(f).returncode,0)
    def test_valid(self): self.assertEqual(self.launch().returncode,0)
    def test_status(self): self.assertEqual(self.launch(mode='status').returncode,0)
    def test_live_without_consent(self): self.assertNotEqual(self.launch(mode='run').returncode,0)
    def test_run_name_traversal(self): self.reject(lambda d:d.update(name='../escape'))
    def test_shot_traversal(self): self.reject(lambda d:d['jobs'][0].update(id='../bad'))
    def test_input_traversal(self): self.reject(lambda d:d['jobs'][0]['frames'][0].update(path='../sample.png'))
    def test_output_traversal(self): self.reject(lambda d:d['jobs'][0].update(out='../out.mp4'))
    def test_invalid_digest(self): self.reject(lambda d:d['jobs'][0]['frames'][0].update(md5='0'*32))
    def test_budget(self): self.reject(lambda d:d.update(cap=9))
    def test_price_missing(self): self.reject(lambda d:d['jobs'][0].pop('price'))
    def test_upscale_price_missing(self): self.reject(lambda d:d['jobs'][0].pop('upscale_price'))
    def test_duplicate_frames(self): self.reject(lambda d:d['jobs'][0]['frames'].append(copy.deepcopy(d['jobs'][0]['frames'][0])))
    def test_duplicate_job(self): self.reject(lambda d:d['jobs'].append(copy.deepcopy(d['jobs'][0])))
    def test_unsupported_duration(self): self.reject(lambda d:d['jobs'][0].update(duration=9))
    def test_omni(self):
        def alter(d): d['model']='Omni 1.2 Flash';d['jobs'][0]['duration']=10
        self.assertEqual(self.launch(alter).returncode,0)
if __name__=='__main__': unittest.main(verbosity=2)
