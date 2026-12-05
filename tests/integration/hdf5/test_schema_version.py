import warnings
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import h5py

from pynwb import NWBHDF5IO, get_manager
from pynwb.testing.mock.file import mock_NWBFile


class TestSchemaVersion(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'test.nwb'

    def test_schema_version_warning(self):
        for operation in ('write', 'export', 'read'):
            for version, expected_warning in (
                ('2.12.0-alpha', True),
                ('2.12.0-beta.1', True),
                ('2.12.0.dev1', True),
                ('2.12.0-rc1', True),
                ('2.12.0rc1', True),
                ('2.12.0', False),
                ('2.6.0-alpha', False),
            ):
                with self.subTest(operation=operation, version=version):
                    self.check_schema_version_warning(version, expected_warning, operation)

    def check_schema_version_warning(self, version, expected_warning, operation):
        manager = get_manager()
        if operation == 'write':
            manager.namespace_catalog.get_spec('core', 'NWBFile').get_attribute('nwb_version')['value'] = version
        else:
            with NWBHDF5IO(self.path, mode='w') as io:
                io.write(mock_NWBFile())
            with h5py.File(self.path, 'r+') as file:
                file.attrs['nwb_version'] = version

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            if operation == 'write':
                with NWBHDF5IO(self.path, mode='w', manager=manager) as io:
                    io.write(mock_NWBFile())
            elif operation == 'export':
                with NWBHDF5IO(self.path) as src_io:
                    with NWBHDF5IO(self.path.parent / 'export.nwb', mode='w') as io:
                        io.export(src_io=src_io)
            else:
                with NWBHDF5IO(self.path) as io:
                    io.read()
        schema_warnings = [w for w in caught if 'unreleased core schema' in str(w.message)]
        self.assertEqual(len(schema_warnings), int(expected_warning))
        if expected_warning:
            self.assertIn(version, str(schema_warnings[0].message))
            self.assertIs(schema_warnings[0].category, UserWarning)


    def test_schema_version_no_warning(self):
        for version in (None, '2.11.0', b'2.6.0-alpha'):
            with self.subTest(version=version), warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                NWBHDF5IO._check_schema_version(version)
            self.assertFalse(caught)

    def test_schema_version_bytes_warning(self):
        with self.assertWarnsRegex(UserWarning, "unreleased core schema version '2.12.0-alpha'"):
            NWBHDF5IO._check_schema_version(b'2.12.0-alpha')

    def test_read_skip_version_check(self):
        with NWBHDF5IO(self.path, mode='w') as io:
            io.write(mock_NWBFile())
        with h5py.File(self.path, 'r+') as file:
            file.attrs['nwb_version'] = '2.12.0-alpha'
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            with NWBHDF5IO(self.path) as io:
                io.read(skip_version_check=True)
        self.assertFalse([w for w in caught if 'unreleased core schema' in str(w.message)])
