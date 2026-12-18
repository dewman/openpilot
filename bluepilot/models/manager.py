"""Offroad model downloads and Favorites prefetch, layered over SunnyPilot."""
import os
import asyncio
import shutil
import time

from openpilot.cereal import custom
from openpilot.common.hardware.hw import Paths
from openpilot.common.swaglog import cloudlog
from openpilot.sunnypilot.models.manager import ModelManagerSP, DownloadCancelled
from openpilot.sunnypilot.models.helpers import verify_file
from openpilot.bluepilot.models.cache import (
  FAVORITES, CACHE_STATUS, artifacts, favorite_refs, signature, pinned_favorites,
)


class ModelManagerBP(ModelManagerSP):
  def __init__(self):
    super().__init__()
    self.prefetching = None
    self.verified = {}
    self.retry_at = {}

  def _process_download_requests(self):
    super()._process_download_requests()
    if self.params.get_bool('IsOffroad') and not self.params.get('ModelManager_DownloadRef'):
      self._idle_tasks()

  def _download_interrupted(self):
    if self.params.get_bool('IsOffroad') is False:
      return True
    if self.prefetching:
      return self.params.get('ModelManager_DownloadRef') is not None or self.prefetching not in favorite_refs(self.params)
    return super()._download_interrupted()

  async def _prefetch(self, bundle, directory):
    from openpilot.sunnypilot.models.helpers import ACTIVE_BUNDLE_KEYS
    protected = {name: digest for key in ACTIVE_BUNDLE_KEYS.values()
                 if (selected := self.params.get(key)) for name, digest in artifacts(selected).items()}
    files = artifacts(bundle)
    for model in custom.ModelManagerSP.ModelBundle(**bundle).models:
      if self._download_interrupted():
        raise DownloadCancelled('Favorite prefetch interrupted')
      artifact = model.artifact
      name = artifact.fileName
      target = os.path.join(directory, name)
      if await verify_file(target, files[name]):
        continue
      if name in protected and protected[name] != files[name]:
        raise ValueError('Favorite conflicts with an active model')
      if not artifact.downloadUri.uri:
        raise ValueError('Favorite has no download URL')
      # Use the normal resumable downloader and hash verification. Publish only
      # complete files, keeping interrupted transfers for the next offroad run.
      staging = os.path.join(directory, '.bp-download-' + files[name])
      os.makedirs(staging, exist_ok=True)
      await super()._process_artifact(artifact, staging)
      if self._download_interrupted():
        raise DownloadCancelled('Favorite prefetch interrupted')
      os.replace(os.path.join(staging, name), target)
      if not os.listdir(staging):
        os.rmdir(staging)

  def _pin_favorites(self):
    refs = favorite_refs(self.params)
    pinned = {ref: value for ref, value in pinned_favorites(self.params).items() if ref in refs}
    for source, bundles in self.source_models.items():
      for bundle in bundles:
        if bundle.ref in refs:
          # Favor current compatible metadata over obsolete pinned catalog entries.
          pinned[bundle.ref] = {'source': source, 'bundle': bundle.to_dict()}
    if self.params.get(FAVORITES) != pinned:
      self.params.put(FAVORITES, pinned, block=True)
    return pinned

  def _idle_tasks(self):
    if not favorite_refs(self.params) and not self.params.get(FAVORITES):
      return
    pinned = self._pin_favorites()
    statuses = self.params.get(CACHE_STATUS) or {}
    statuses = {ref: statuses.get(ref, {'state': 'pending'}) for ref in favorite_refs(self.params)}
    directory = Paths.model_root()
    os.makedirs(directory, exist_ok=True)
    for ref, entry in pinned.items():
      bundle = entry['bundle']
      before = signature(bundle, directory)
      if before is not None and self.verified.get(ref) == before:
        statuses[ref] = {'state': 'ready', 'signature': before}
        continue
      statuses[ref] = {'state': 'pending'}
      if time.monotonic() < self.retry_at.get(ref, 0) or self.params.get('ModelManager_DownloadRef') is not None:
        continue
      if not self.params.get_bool('IsOffroad'):
        break
      statuses[ref] = {'state': 'downloading'}
      self.params.put(CACHE_STATUS, statuses, block=True)
      foreground, self.selected_bundle = self.selected_bundle, None
      self.prefetching = ref
      try:
        # Prefetch does not call _download_bundle: it must never activate a favorite.
        asyncio.run(self._prefetch(bundle, directory))
        after = signature(bundle, directory)
        if after is None:
          raise ValueError('Favorite files missing after verification')
        self.verified[ref] = after
        statuses[ref] = {'state': 'ready', 'signature': after}
      except DownloadCancelled:
        statuses[ref] = {'state': 'pending'}
        break
      except Exception:
        statuses[ref] = {'state': 'pending' if self._download_interrupted() else 'failed'}
        self.retry_at[ref] = time.monotonic() + 60
        cloudlog.exception('BluePilot Favorite caching failed')
      finally:
        self.selected_bundle = foreground
        self.prefetching = None
        self.params.put(CACHE_STATUS, statuses, block=True)
    if self.params.get(CACHE_STATUS) != statuses:
      self.params.put(CACHE_STATUS, statuses, block=True)

  def clear_model_cache(self):
    # Pinning Favorites also protects them from the existing Clear Cache action.
    from openpilot.sunnypilot.models.helpers import ACTIVE_BUNDLE_KEYS, get_selected_bundle
    keep = set()
    for source in ACTIVE_BUNDLE_KEYS:
      if bundle := get_selected_bundle(self.params, source):
        keep.update(artifacts(bundle.to_dict()))
    from openpilot.bluepilot.models.warmup import marker_path
    for entry in self._pin_favorites().values():
      keep.update(artifacts(entry['bundle']))
      keep.add(marker_path(entry['bundle'], entry['source'], Paths.model_root()).name)
    for name in os.listdir(Paths.model_root()):
      path = os.path.join(Paths.model_root(), name)
      if name.startswith('.bp-download-') and os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
      elif os.path.isfile(path) and name not in keep and not any(name.startswith(f'{base}.') and name.endswith('.cache') for base in keep):
        os.unlink(path)


def main():
  ModelManagerBP().main_thread()
