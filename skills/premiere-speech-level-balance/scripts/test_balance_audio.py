"""Synthetic audio integration; no user media or Premiere interaction."""
import hashlib,json,shutil,subprocess,sys,tempfile,unittest,wave,math,array
from pathlib import Path

@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg/FFprobe not available')
class AudioTests(unittest.TestCase):
    def source(self,path):
        values=array.array('h',(int(math.sin(2*math.pi*440*i/48000)*(1800 if i<480000 else 9000)) for i in range(960000)))
        if sys.byteorder!='little':values.byteswap()
        with wave.open(str(path),'wb') as w:w.setparams((1,2,48000,0,'NONE','not compressed'));w.writeframes(values.tobytes())
    def run_cli(self,src,out,report,samples=960000,mode='balance'):
        return subprocess.run([sys.executable,str(Path(__file__).with_name('balance_audio.py')),'--input',str(src),'--output',str(out),'--report',str(report),'--samples',str(samples),'--mode',mode],capture_output=True,text=True,encoding='utf-8',errors='replace')
    def test_modes_preserve_samples_and_source_without_claiming_listening(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);src=d/'source.wav';self.source(src);digest=hashlib.sha256(src.read_bytes()).hexdigest()
            for mode in ['balance','words']:
                out=d/(mode+'.wav');report=d/(mode+'.json');p=self.run_cli(src,out,report,mode=mode)
                self.assertEqual(p.returncode,0,p.stderr[-2000:]);r=json.loads(report.read_text('utf-8'))
                self.assertEqual(r['samples'],960000);self.assertFalse(r['listened']);self.assertFalse(r['imported_into_premiere'])
                self.assertLessEqual(r['after']['true_peak_dbtp'],-2.8)
                self.assertEqual(r['status'],'rendered_and_numerically_measured_listening_pending')
                self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(),digest)
                first=hashlib.sha256(out.read_bytes()).hexdigest();p=self.run_cli(src,out,report,mode=mode)
                self.assertNotEqual(p.returncode,0);self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest(),first)
    def test_wrong_duration_does_not_write_output(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);src=d/'source.wav';self.source(src);out=d/'bad.wav';report=d/'bad.json'
            self.assertNotEqual(self.run_cli(src,out,report,samples=48000).returncode,0)
            self.assertFalse(out.exists());self.assertFalse(report.exists())

if __name__=='__main__':unittest.main()
