import pandas as pd
import numpy as np
from numpy.testing import assert_array_equal

from pynwb import NWBFile, NWBHDF5IO, TimeSeries
from pynwb.core import ScratchData
from pynwb.testing import NWBH5IOMixin, TestCase, remove_test_file
from pynwb.testing.mock.file import mock_NWBFile


class TestScratchDataIO(NWBH5IOMixin, TestCase):

    def setUpContainer(self):
        """ Return the test ScratchData to read/write """
        return ScratchData(name='foo', data=[1, 2, 3, 4], description='test scratch')

    def addContainer(self, nwbfile):
        """ Add the test ScratchData to the given NWBFile """
        nwbfile.add_scratch(self.container)

    def getContainer(self, nwbfile):
        """ Return the test ScratchData from the given NWBFile """
        return nwbfile.get_scratch('foo', convert=False)

    def roundtrip_scratch(self, data, case, **kwargs):
        self.filename = 'test_scratch_%s.nwb' % case
        description = 'a file to test writing and reading a scratch data of type %s' % case
        identifier = 'TEST_scratch_%s' % case
        nwbfile = NWBFile(session_description=description,
                          identifier=identifier,
                          session_start_time=self.start_time,
                          file_create_date=self.create_date)
        nwbfile.add_scratch(data, name='foo', **kwargs)

        self.writer = NWBHDF5IO(self.filename, mode='w')
        self.writer.write(nwbfile)
        self.writer.close()

        self.reader = NWBHDF5IO(self.filename, mode='r')
        self.read_nwbfile = self.reader.read()
        return self.read_nwbfile.get_scratch('foo')

    def test_scratch_convert_int(self):
        data = 2
        ret = self.roundtrip_scratch(data, 'int', description='test scratch')
        self.assertEqual(data, ret)
        self.validate()

    def test_scratch_convert_list(self):
        data = [1, 2, 3, 4]
        ret = self.roundtrip_scratch(data, 'list', description='test scratch')
        assert_array_equal(data, ret)
        self.validate()

    def test_scratch_convert_ndarray(self):
        data = np.array([1, 2, 3, 4])
        ret = self.roundtrip_scratch(data, 'ndarray', description='test scratch')
        assert_array_equal(data, ret)
        self.validate()

    def test_scratch_convert_DataFrame_table_desc(self):
        """Test round trip convert of DataFrame with a table description"""
        data = pd.DataFrame(data={'col1': [1, 2, 3, 4], 'col2': ['a', 'b', 'c', 'd']})
        self.roundtrip_scratch(data, 'DataFrame', description='my_table')
        ret = self.read_nwbfile.get_scratch('foo', convert=False)
        ret_df = ret.to_dataframe()
        self.assertEqual(ret.description, 'my_table')
        assert_array_equal(data.values, ret_df.values)
        assert_array_equal(data.index.values, ret_df.index.values)
        self.validate()

    def test_scratch_container(self):
        data = TimeSeries(
            name='test_ts',
            data=[1, 2, 3, 4, 5],
            unit='unit',
            timestamps=[1.1, 1.2, 1.3, 1.4, 1.5]
        )
        nwbfile = NWBFile(
            session_description='test',
            identifier='test',
            session_start_time=self.start_time,
            file_create_date=self.create_date
        )
        nwbfile.add_scratch(data)

        self.writer = NWBHDF5IO(self.filename, mode='w')
        self.writer.write(nwbfile)
        self.writer.close()

        self.reader = NWBHDF5IO(self.filename, mode='r')
        self.read_nwbfile = self.reader.read()
        ret = self.read_nwbfile.get_scratch('test_ts')

        self.assertContainerEqual(data, ret)
        self.validate()


class TestScratchLinks(TestCase):
    """Test reading scratch objects that are stored as links to another file."""

    def setUp(self):
        self.source_path = "test_scratch_links_source.nwb"
        self.copy_path = "test_scratch_links_copy.nwb"
        self.export_path = "test_scratch_links_export.nwb"

        nwbfile = mock_NWBFile()
        nwbfile.add_scratch(np.arange(3), name="array", description="an array")
        nwbfile.add_scratch(TimeSeries(name="series", data=[1.0, 2.0], unit="unit", rate=1.0))
        nwbfile.add_scratch(pd.DataFrame({"a": [1, 2]}), name="table", description="a table")
        with NWBHDF5IO(self.source_path, "w") as io:
            io.write(nwbfile)

        # the ScratchData and TimeSeries still belong to the source file, so they are written as external links
        with NWBHDF5IO(self.source_path, "r") as source_io:
            nwbfile_copy = source_io.read().copy()
            with NWBHDF5IO(self.copy_path, "w", manager=source_io.manager) as copy_io:
                copy_io.write(nwbfile_copy)

    def tearDown(self):
        for path in (self.source_path, self.copy_path, self.export_path):
            remove_test_file(path)

    def check_scratch(self, path):
        with NWBHDF5IO(path, "r") as io:
            nwbfile = io.read()
            self.assertSetEqual(set(nwbfile.scratch), {"array", "series", "table"})
            assert_array_equal(nwbfile.get_scratch("array"), np.arange(3))
            assert_array_equal(nwbfile.get_scratch("series").data[:], [1.0, 2.0])
            assert_array_equal(nwbfile.get_scratch("table")["a"], [1, 2])

    def test_read_copy(self):
        self.check_scratch(self.copy_path)

    def test_export_copy(self):
        with NWBHDF5IO(self.copy_path, "r") as read_io:
            with NWBHDF5IO(self.export_path, "w") as export_io:
                export_io.export(src_io=read_io, nwbfile=read_io.read())
        self.check_scratch(self.export_path)
