import json
import os
import subprocess
import sys
import tempfile
import pynwb
import unittest
from pathlib import Path
from unittest.mock import patch


class TestTypemapCache(unittest.TestCase):
    """Tests for the typemap caching functionality."""

    def setUp(self):
        """Set up a temporary directory for cache files."""

        # create mock resources variables for testing
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_resources = getattr(pynwb, '__resources')
        self.mock_resources = dict(
            namespace_path=self.original_resources['namespace_path'],
            user_cache_dir=Path(self.temp_dir.name) / "pynwb" / pynwb.__version__,
            cached_typemap_path=Path(self.temp_dir.name) / "pynwb" / pynwb.__version__ / 'pynwb_core_typemap.pkl',
        )

        # make the cache directories if they do not exist
        Path(self.mock_resources['user_cache_dir']).mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        """Clean up temporary directory and restore environment."""
        self.temp_dir.cleanup()

    @patch.dict(os.environ, {'PYNWB_NO_CACHE_DIR': '1'})
    def test_typemap_cache_disabled(self):
        """Test that caching is disabled when environment variable is set."""
        with patch.object(pynwb, '__resources', self.mock_resources):
            # Remove any existing cache files before we start, make the cache_dir
            cache_path = Path(self.mock_resources['cached_typemap_path'])
            cache_path.unlink(missing_ok=True)

            # Force a reload of the core namespace
            load_func = getattr(pynwb, '__load_core_namespace')
            load_func()

            # Verify the cache file was not created
            self.assertFalse(cache_path.exists())

    @patch.dict(os.environ, {'PYNWB_NO_CACHE_DIR': '0'})
    def test_typemap_cache_error_handling(self):
        """Test error handling when encountering write errors to cache directory"""
        with patch.object(pynwb, '__resources', self.mock_resources):
            # Remove any existing cache file
            cache_path = Path(self.mock_resources['cached_typemap_path'])
            cache_path.unlink(missing_ok=True)

            # Mock open to raise a permission error when trying to write
            with patch('builtins.open', side_effect=PermissionError("Permission denied")):
                load_func = getattr(pynwb, '__load_core_namespace')
                load_func()

            # check that cache file was not written
            self.assertFalse(cache_path.exists())


class TestImportRedundantTypeMaps(unittest.TestCase):
    """Tests that importing pynwb avoids redundant TypeMap creation and merging."""

    def _run_import_probe(self, env_overrides=None):
        code = (
            "import json, hdmf.build\n"
            "orig_init = hdmf.build.TypeMap.__init__\n"
            "orig_merge = hdmf.build.TypeMap.merge\n"
            "counts = {'init': 0, 'merge': 0}\n"
            "def tracked_init(self, *args, **kwargs):\n"
            "    counts['init'] += 1\n"
            "    return orig_init(self, *args, **kwargs)\n"
            "def tracked_merge(self, *args, **kwargs):\n"
            "    counts['merge'] += 1\n"
            "    return orig_merge(self, *args, **kwargs)\n"
            "hdmf.build.TypeMap.__init__ = tracked_init\n"
            "hdmf.build.TypeMap.merge = tracked_merge\n"
            "import pynwb\n"
            "import hdmf.common\n"
            "counts['legacy_initialized'] = getattr(pynwb.legacy, '__TYPE_MAP') is not None\n"
            "counts['hdmf_has_core'] = 'core' in hdmf.common.get_type_map(copy=False).namespace_catalog.namespaces\n"
            "counts['pynwb_has_core'] = 'core' in pynwb.get_type_map(copy=False).namespace_catalog.namespaces\n"
            "print(json.dumps(counts))\n"
        )
        env = os.environ.copy()
        if env_overrides:
            env.update(env_overrides)
        res = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            check=True,
            env=env,
        )
        return json.loads(res.stdout.strip().splitlines()[-1])

    def test_import_uncached_no_redundant_typemaps(self):
        """Uncached import should only construct hdmf-common and pynwb TypeMaps (no extra copies)."""
        result = self._run_import_probe({"PYNWB_NO_CACHE_DIR": "1"})
        self.assertEqual(result["init"], 2)
        self.assertEqual(result["merge"], 1)
        self.assertFalse(result["legacy_initialized"])
        self.assertFalse(result["hdmf_has_core"])
        self.assertTrue(result["pynwb_has_core"])

    def test_import_cached_no_redundant_typemaps(self):
        """Cached import should load the pickled TypeMap without building/merging a throwaway TypeMap."""
        # Prime the cache first
        self._run_import_probe({"PYNWB_NO_CACHE_DIR": "0"})
        # Measure cached import
        result = self._run_import_probe({"PYNWB_NO_CACHE_DIR": "0"})
        self.assertEqual(result["init"], 1)
        self.assertEqual(result["merge"], 0)
        self.assertFalse(result["legacy_initialized"])
        self.assertFalse(result["hdmf_has_core"])
        self.assertTrue(result["pynwb_has_core"])

    def test_legacy_typemap_lazy_initialization(self):
        """Calling pynwb.legacy.get_type_map() lazily initializes legacy mappers without mutating global TypeMap."""
        from pynwb.testing.mock.base import mock_TimeSeries

        legacy_tm = pynwb.legacy.get_type_map()
        global_tm = pynwb.get_type_map(copy=False)

        self.assertIsNot(legacy_tm, global_tm)

        container = pynwb.NWBContainer(name="test")
        ts = mock_TimeSeries()

        self.assertIs(type(legacy_tm.get_map(container)), pynwb.legacy.ObjectMapper)
        self.assertIsNot(type(global_tm.get_map(container)), pynwb.legacy.ObjectMapper)
        # Verify legacy io mappers registered via @register_map are applied
        self.assertIs(type(legacy_tm.get_map(ts)), pynwb.legacy.io.base.TimeSeriesMap)
        self.assertIsNot(type(global_tm.get_map(ts)), pynwb.legacy.io.base.TimeSeriesMap)
        # Subsequent calls return the same cached legacy TypeMap
        self.assertIs(pynwb.legacy.get_type_map(), legacy_tm)
