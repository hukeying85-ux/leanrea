import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("gpu_ctl", Path(__file__).parents[1] / "scripts/gpu_ctl.py")
ctl = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ctl)


class RelayTest(unittest.TestCase):
    def run_job(self, status, videos=0, timeout=8400):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "payload.py"
            source.write_text("print('test')")
            captured = []
            def run(cmd, **kwargs):
                captured.append(cmd)
                if cmd[:3] == ["kaggle", "kernels", "status"]:
                    return subprocess.CompletedProcess(cmd, 0, status, "")
                if cmd[:3] == ["kaggle", "kernels", "output"]:
                    out = Path(cmd[cmd.index('-p') + 1])
                    for i in range(videos):
                        (out / f'{i}.mp4').write_bytes(b'video')
                return subprocess.CompletedProcess(cmd, 0, "ok", "")
            job = {"id":"test", "script_path":str(source), "timeout_sec":timeout, "upload_bundle":False}
            with patch.object(ctl, "resolve_kaggle_env", return_value=({}, "test")), patch.object(ctl.shutil, "which", return_value="kaggle"), patch.object(ctl, "get_kaggle_username", return_value="user"), patch.object(ctl, "run_cmd", side_effect=run), patch.object(ctl.time, "sleep"):
                try:
                    ctl.execute_kaggle_job(job, d)
                except RuntimeError:
                    pass
            return json.loads((Path(d) / 'result.json').read_text()), captured

    def test_kernel_runtime_not_silently_capped(self):
        result, calls = self.run_job("KernelWorkerStatus.COMPLETE", videos=1)
        self.assertEqual(result['status'], 'completed')
        push = next(c for c in calls if len(c) > 2 and c[1] == '-c')
        self.assertIn("tout = '8400'", push[2])

    def test_complete_without_video_not_success(self):
        result, _ = self.run_job("KernelWorkerStatus.COMPLETE")
        self.assertEqual(result['status'], 'missing_outputs')
        self.assertIsNone(result['bundle_upload'])

    def test_cancel_not_success(self):
        result, _ = self.run_job("KernelWorkerStatus.CANCEL_ACKNOWLEDGED")
        self.assertEqual(result['status'], 'failed')
        self.assertIsNone(result['bundle_upload'])

    def test_timeout_not_success(self):
        result, _ = self.run_job("KernelWorkerStatus.RUNNING", timeout=0)
        self.assertEqual(result['status'], 'pushed_async')
        self.assertIsNone(result['bundle_upload'])

    def test_output_does_not_count_stale_video(self):
        with tempfile.TemporaryDirectory() as d:
            output = Path(d) / "outputs"
            output.mkdir()
            (output / "old.mp4").write_bytes(b"stale")
            def run(cmd, **kwargs):
                return subprocess.CompletedProcess(cmd, 0, "ok", "")
            job = {"id": "test", "mode": "output", "upload_bundle": False}
            with patch.object(ctl, "resolve_kaggle_env", return_value=({}, "test")), patch.object(ctl.shutil, "which", return_value="kaggle"), patch.object(ctl, "get_kaggle_username", return_value="user"), patch.object(ctl, "run_cmd", side_effect=run):
                with self.assertRaisesRegex(RuntimeError, "did not produce"):
                    ctl.execute_kaggle_job(job, d)
            result = json.loads((Path(d) / "result.json").read_text())
            self.assertEqual(result["status"], "failed")
            self.assertFalse((output / "old.mp4").exists())

    def test_bubu_rejects_tpu(self):
        job = {'id':'test', 'accelerator':'TPU', 'script_path':'cloud-gpu/scripts/kaggle_bubu_multimethod_v5.py'}
        with patch.object(ctl, 'resolve_kaggle_env', return_value=({}, 'test')), patch.object(ctl.shutil, 'which', return_value='kaggle'), patch.object(ctl, 'get_kaggle_username', return_value='user'):
            with self.assertRaisesRegex(ValueError, 'requires CUDA'):
                ctl.execute_kaggle_job(job, '.')

if __name__ == '__main__':
    unittest.main()
