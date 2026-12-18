"""Offline Favorite preparation using real Params, model manifests and file hashes."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

from openpilot.cereal import custom
from openpilot.common.hardware.hw import Paths
from openpilot.common.params import Params
from openpilot.bluepilot.models.cache import FAVORITES, ready_bundle, signature
from openpilot.bluepilot.models.manager import ModelManagerBP
from openpilot.bluepilot.models.switch import ACTIVE_KEYS, PENDING, stage_bundle
from openpilot.bluepilot.models.warmup import publish_ready, run_worker, switch_ready_bundle
from openpilot.sunnypilot.models.helpers import REQUIRED_JSON_VERSION

BODY = b'favorite weights'


def bundle(ref):
  uri = {'uri': 'https://invalid.example/model', 'sha256': hashlib.sha256(BODY).hexdigest()}
  return custom.ModelManagerSP.ModelBundle(
    ref=ref, displayName=ref, runner='tinygrad', minimumSelectorVersion=REQUIRED_JSON_VERSION,
    models=[{'artifact': {'fileName': ref + '.pkl', 'downloadUri': uri}}],
  )


class TestModelCache(unittest.TestCase):
  def setUp(self):
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.root = Path(tmp.name)
    self.params = Params(str(self.root / 'params'))
    self.params.put_bool('IsOffroad', True, block=True)
    self.params.put('ModelManager_Favs', 'first;second', block=True)
    self.params.put(ACTIVE_KEYS['qcom'], bundle('current').to_dict(), block=True)
    paths = patch.object(Paths, 'model_root', return_value=str(self.root))
    paths.start()
    self.addCleanup(paths.stop)

    def download(url, path, artifact):
      Path(path).write_bytes(BODY)

    manager = self.manager = ModelManagerBP.__new__(ModelManagerBP)
    manager.params = self.params
    manager.prefetching = False
    manager.verified, manager.retry_at, manager._download_start_times = {}, {}, {}
    manager.selected_bundle = None
    manager._report_status = Mock()
    manager.source_models = {'qcom': [bundle('first'), bundle('second'), bundle('other')]}
    self.download = AsyncMock(side_effect=download)
    manager._download_with_retries = self.download

  def test_only_favorites_are_cached_and_never_activated(self):
    self.manager._process_download_requests()
    self.assertEqual(self.download.call_count, 2)
    self.assertFalse((self.root / 'other.pkl').exists())
    self.assertEqual(self.params.get(ACTIVE_KEYS['qcom']), bundle('current').to_dict())
    self.assertIsNone(self.params.get(ACTIVE_KEYS['chestnut']))
    self.manager.source_models = {}
    self.manager.verified.clear()
    self.manager._idle_tasks()
    self.assertEqual(self.download.call_count, 2)
    for ref in ('first', 'second'):
      self.assertTrue(ready_bundle(self.params, bundle(ref).to_dict(), 'qcom'))
    self.params.put('ModelManager_Favs', 'second', block=True)
    self.manager.clear_model_cache()
    self.assertEqual(set(self.params.get(FAVORITES)), {'second'})
    self.assertFalse((self.root / 'first.pkl').exists())
    self.assertTrue((self.root / 'second.pkl').exists())

  def test_onroad_and_manual_selection_preempt_prefetch(self):
    self.params.put_bool('IsOffroad', False, block=True)
    self.manager._process_download_requests()
    self.params.put_bool('IsOffroad', True, block=True)
    self.params.put('ModelManager_DownloadRef', 'manual', block=True)
    self.manager._idle_tasks()
    self.download.assert_not_called()

  def test_failed_download_preserves_existing_file(self):
    def corrupt(url, path, artifact):
      Path(path).write_bytes(b'truncated')
    self.download.side_effect = corrupt
    target = self.root / 'first.pkl'
    target.write_bytes(b'previous')
    with patch('openpilot.bluepilot.models.manager.cloudlog'):
      self.manager._idle_tasks()
    self.assertEqual(target.read_bytes(), b'previous')
    self.assertFalse(ready_bundle(self.params, bundle('first').to_dict(), 'qcom'))

  def test_stage_requires_verified_prepared_current_favorite(self):
    self.manager._idle_tasks()
    self.params.put_bool('IsOffroad', False, block=True)
    model = bundle('first').to_dict()
    with self.assertRaises(ValueError):
      stage_bundle(self.params, model, 'qcom')
    cache = self.root / 'first.pkl.camera.cache'
    cache.write_bytes(b'compiled')
    with patch('openpilot.bluepilot.models.warmup.prepared_cache_paths', return_value=[cache.name]):
      publish_ready(self.params, model, 'qcom', self.root, signature(model, self.root))
    self.assertTrue(switch_ready_bundle(self.params, model, 'qcom'))
    self.assertFalse(switch_ready_bundle(self.params, model, 'chestnut'))
    stage_bundle(self.params, model, 'qcom', warned=True)
    self.assertEqual(self.params.get(PENDING)['bundle'], model)
    self.assertIsNone(self.params.get('ModelManager_DownloadRef'))
    self.params.remove(PENDING)
    self.params.put('ModelManager_Favs', 'second', block=True)
    self.assertFalse(switch_ready_bundle(self.params, model, 'qcom'))
    self.params.put('ModelManager_Favs', 'first', block=True)
    cache.write_bytes(b'rebuilt')
    self.assertFalse(switch_ready_bundle(self.params, model, 'qcom'))
    (self.root / 'first.pkl').write_bytes(b'changed')
    self.assertFalse(ready_bundle(self.params, model, 'qcom'))

  def test_worker_stops_at_ignition(self):
    self.params.put_bool('IsOffroad', False, block=True)
    worker = Mock(exitcode=0)
    worker.is_alive.return_value = True
    self.assertFalse(run_worker(worker, self.params))
    worker.terminate.assert_called_once()
    worker.kill.assert_called_once()

  def test_ignition_interruption_keeps_partial_download_private_for_resume(self):
    from openpilot.sunnypilot.models.manager import DownloadCancelled
    self.params.put('ModelManager_Favs', 'first', block=True)
    target = self.root / 'first.pkl'

    def interrupted(url, path, artifact):
      Path(path).write_bytes(BODY[:5])
      self.params.put_bool('IsOffroad', False, block=True)
      raise DownloadCancelled('ignition')

    def resumed(url, path, artifact):
      self.assertEqual(Path(path).read_bytes(), BODY[:5])
      Path(path).write_bytes(BODY)

    self.download.side_effect = interrupted
    self.manager._process_download_requests()
    self.assertFalse(target.exists())
    self.assertFalse(ready_bundle(self.params, bundle('first').to_dict(), 'qcom'))
    self.params.put_bool('IsOffroad', True, block=True)
    self.download.side_effect = resumed
    self.manager._process_download_requests()
    self.assertEqual(target.read_bytes(), BODY)
    self.assertTrue(ready_bundle(self.params, bundle('first').to_dict(), 'qcom'))
