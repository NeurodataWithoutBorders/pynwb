import numpy as np
import pandas as pd
from datetime import datetime
from dateutil import tz

from pynwb.epoch import TimeIntervals
from pynwb import TimeSeries, NWBFile
from pynwb.base import TimeSeriesReference, TimeSeriesReferenceVectorData
from pynwb.testing import TestCase

from hdmf.backends.hdf5 import H5DataIO


class TimeIntervalsTest(TestCase):

    def test_init(self):
        tstamps = np.arange(1.0, 100.0, 0.1, dtype=np.float64)
        ts = TimeSeries(name="test_ts", data=list(range(len(tstamps))), unit='unit', timestamps=tstamps)
        ept = TimeIntervals(name='epochs', description="TimeIntervals unittest")
        self.assertEqual(ept.name, 'epochs')
        ept.add_interval(10.0, 20.0, ["test", "unittest", "pynwb"], ts)
        row = ept[0]
        self.assertEqual(row.index[0], 0)
        self.assertEqual(row.loc[0]['start_time'], 10.0)
        self.assertEqual(row.loc[0]['stop_time'], 20.0)
        self.assertEqual(row.loc[0]['tags'], ["test", "unittest", "pynwb"])
        self.assertEqual(row.loc[0]['timeseries'], [(90, 100, ts)])

    def get_timeseries(self):
        return [
            TimeSeries(name='a', data=[1]*11, unit='unit', timestamps=np.linspace(0, 1, 11)),
            TimeSeries(name='b', data=[1]*13, unit='unit', timestamps=np.linspace(0.1, 5, 13)),
        ]

    def get_dataframe(self):
        tsa, tsb = self.get_timeseries()
        return pd.DataFrame({
            'foo': [1, 2, 3, 4],
            'bar': ['fish', 'fowl', 'dog', 'cat'],
            'start_time': [0.2, 0.25, 0.30, 0.35],
            'stop_time': [0.25, 0.30, 0.40, 0.45],
            'timeseries': [[TimeSeriesReference(idx_start=0, count=11, timeseries=tsa)],
                           [TimeSeriesReference(idx_start=0, count=13, timeseries=tsb)],
                           [],
                           [TimeSeriesReference(idx_start=4, count=6, timeseries=tsb),
                            TimeSeriesReference(idx_start=3, count=4, timeseries=tsa)]],
            'keys': ['q', 'w', 'e', 'r'],
            'tags': [[], [], ['fizz', 'buzz'], ['qaz']]
        })

    def test_dataframe_roundtrip(self):
        df = self.get_dataframe()
        epochs = TimeIntervals.from_dataframe(df, name='test epochs')
        obtained = epochs.to_dataframe()

        self.assertTupleEqual(obtained.loc[3, 'timeseries'][1], df.loc[3, 'timeseries'][1])
        self.assertIsInstance(epochs.timeseries, TimeSeriesReferenceVectorData)
        self.assertIsInstance(obtained.loc[3, 'timeseries'][1], TimeSeriesReference)
        self.assertIsInstance(df.loc[3, 'timeseries'][1], TimeSeriesReference)
        self.assertEqual(obtained.loc[2, 'foo'], df.loc[2, 'foo'])

    def test_dataframe_roundtrip_drop_ts(self):
        df = self.get_dataframe()
        epochs = TimeIntervals.from_dataframe(df, name='test epochs')
        self.assertIsInstance(epochs.timeseries, TimeSeriesReferenceVectorData)
        obtained = epochs.to_dataframe(exclude=set(['timeseries', 'timeseries_index']))

        self.assertNotIn('timeseries', obtained.columns)
        self.assertEqual(obtained.loc[2, 'foo'], df.loc[2, 'foo'])

    def test_add_interval_basic(self):
        """Test adding interval with just start/stop times"""
        epochs = TimeIntervals(name='test_epochs')
        epochs.add_interval(start_time=10.0, stop_time=20.0)
        row = epochs[0]
        self.assertEqual(row.loc[0]['start_time'], 10.0)
        self.assertEqual(row.loc[0]['stop_time'], 20.0)

    def test_add_interval_tags_string(self):
        """Test adding interval with tags as comma-separated string"""
        epochs = TimeIntervals(name='test_epochs')
        epochs.add_interval(start_time=10.0, stop_time=20.0, tags='tag1, tag2, tag3')
        row = epochs[0]
        self.assertEqual(row.loc[0]['tags'], ['tag1', 'tag2', 'tag3'])

    def test_add_interval_tags_string_empty_items(self):
        """Test that empty items of a comma-separated string are not added as tags"""
        epochs = TimeIntervals(name='test_epochs')
        epochs.add_interval(start_time=10.0, stop_time=20.0, tags='tag1, , tag2,')
        row = epochs[0]
        self.assertEqual(row.loc[0]['tags'], ['tag1', 'tag2'])

    def test_add_interval_tags_list(self):
        """Test adding interval with tags as list"""
        epochs = TimeIntervals(name='test_epochs')
        epochs.add_interval(start_time=10.0, stop_time=20.0, tags=['tag1', 'tag2', 'tag3'])
        row = epochs[0]
        self.assertEqual(row.loc[0]['tags'], ['tag1', 'tag2', 'tag3'])

    def test_add_interval_single_timeseries_timestamps(self):
        """Test adding interval with single TimeSeries using timestamps"""
        epochs = TimeIntervals(name='test_epochs')
        ts = TimeSeries(
            name='test_ts',
            data=list(range(100)),
            unit='units',
            timestamps=np.linspace(0, 10, 100)
        )
        epochs.add_interval(start_time=2.0, stop_time=4.0, timeseries=ts)
        row = epochs[0]
        self.assertEqual(len(row.loc[0]['timeseries']), 1)
        ts_ref = row.loc[0]['timeseries'][0]
        self.assertEqual(ts_ref.idx_start, 20)  # at t=2.0
        self.assertEqual(ts_ref.count, 20)      # from t=2.0 to t=4.0

    def test_add_interval_single_timeseries_timestamps_with_dataio(self):
        """Test adding interval with single TimeSeries using timestamps"""
        epochs = TimeIntervals(name='test_epochs')
        ts = TimeSeries(
            name='test_ts',
            data=list(range(100)),
            unit='units',
            timestamps=H5DataIO(np.linspace(0, 10, 100))
        )
        epochs.add_interval(start_time=2.0, stop_time=4.0, timeseries=ts)
        row = epochs[0]
        self.assertEqual(len(row.loc[0]['timeseries']), 1)
        ts_ref = row.loc[0]['timeseries'][0]
        self.assertEqual(ts_ref.idx_start, 20)  # at t=2.0
        self.assertEqual(ts_ref.count, 20)      # from t=2.0 to t=4.0

    def test_add_interval_single_timeseries_rate(self):
        """Test adding interval with single TimeSeries using starting_time and rate"""
        epochs = TimeIntervals(name='test_epochs')
        ts = TimeSeries(
            name='test_ts',
            data=list(range(100)),
            unit='units',
            starting_time=0.0,
            rate=10.0  # 10 samples per second
        )
        epochs.add_interval(start_time=2.0, stop_time=4.0, timeseries=ts)
        row = epochs[0]
        self.assertEqual(len(row.loc[0]['timeseries']), 1)
        ts_ref = row.loc[0]['timeseries'][0]
        self.assertEqual(ts_ref.idx_start, 20)  # at t=2.0
        self.assertEqual(ts_ref.count, 20)      # from t=2.0 to t=4.0

    def test_add_interval_stop_time_before_start_time_raises(self):
        """An interval that ends before it starts cannot be turned into a reference"""
        epochs = TimeIntervals(name='test_epochs')
        ts = TimeSeries(
            name='test_ts',
            data=list(range(10)),
            unit='units',
            starting_time=0.0,
            rate=10.0
        )
        with self.assertRaises(ValueError):
            epochs.add_interval(start_time=2.0, stop_time=1.0, timeseries=ts)

    def test_add_interval_without_timeseries_keeps_an_inverted_interval(self):
        """Files in the wild contain trials that stop before they start; with no reference to
        compute there is nothing to reject"""
        epochs = TimeIntervals(name='test_epochs')
        epochs.add_interval(start_time=2.0, stop_time=1.0)
        self.assertEqual(len(epochs[:]), 1)

    def test_add_interval_with_unix_starting_time_matches_timestamps(self):
        """A starting_time that holds a Unix time loses precision in the product, so the index has
        to be checked against the sample times themselves"""
        starting_time = 1.7e9
        rate = 177.0
        num_samples = 1000
        ts_rate = TimeSeries(
            name='rate_ts',
            data=np.zeros(num_samples, dtype=np.int8),
            unit='units',
            starting_time=starting_time,
            rate=rate
        )
        ts_timestamps = TimeSeries(
            name='timestamps_ts',
            data=np.zeros(num_samples, dtype=np.int8),
            unit='units',
            timestamps=starting_time + np.arange(num_samples) / rate
        )
        for idx in (0, 1, 7, 500, 999):
            start_time = starting_time + idx / rate
            stop_time = start_time + 3 / rate
            epochs = TimeIntervals(name='test_epochs')
            epochs.add_interval(start_time=start_time, stop_time=stop_time,
                                timeseries=[ts_rate, ts_timestamps])
            rate_ref, timestamps_ref = epochs['timeseries'][0]
            self.assertEqual((rate_ref.idx_start, rate_ref.count),
                             (timestamps_ref.idx_start, timestamps_ref.count))
            self.assertEqual((rate_ref.idx_start, rate_ref.count), (idx, min(3, num_samples - idx)))

    def test_add_interval_on_a_sample_of_a_long_recording(self):
        """A boundary that falls exactly on a sample must not pick the next one, even when the
        index is large enough that the float64 spacing of the product exceeds a tiny epsilon"""
        epochs = TimeIntervals(name='test_epochs')
        num_samples = 26000000
        ts = TimeSeries(
            name='test_ts',
            data=np.zeros(num_samples, dtype=np.int8),
            unit='units',
            starting_time=0.0,
            rate=1250.0
        )
        epochs.add_interval(start_time=20649.8048, stop_time=20650.8048, timeseries=ts)

        ts_ref = epochs[0].loc[0]['timeseries'][0]
        self.assertTrue(ts_ref.isvalid())
        # 20649.8048 s at 1250 Hz is sample 25812256, which is where the timestamps layout puts it
        self.assertEqual((ts_ref.idx_start, ts_ref.count), (25812256, 1250))

    def test_add_interval_outside_timeseries_produces_valid_reference(self):
        """Intervals outside the TimeSeries must not produce an out-of-range reference"""
        epochs = TimeIntervals(name='test_epochs')
        ts = TimeSeries(
            name='test_ts',
            data=list(range(10)),
            unit='units',
            starting_time=0.0,
            rate=10.0
        )
        epochs.add_interval(start_time=-5.0, stop_time=-1.0, timeseries=ts)
        epochs.add_interval(start_time=5.0, stop_time=50.0, timeseries=ts)

        before_ref = epochs[:].loc[0]['timeseries'][0]
        after_ref = epochs[:].loc[1]['timeseries'][0]
        self.assertTrue(before_ref.isvalid())
        self.assertTrue(after_ref.isvalid())
        self.assertEqual((before_ref.idx_start, before_ref.count), (0, 0))
        self.assertEqual((after_ref.idx_start, after_ref.count), (9, 0))

    def test_add_interval_partially_outside_timeseries_is_clamped(self):
        """A partially overlapping interval keeps only the samples that exist"""
        epochs = TimeIntervals(name='test_epochs')
        ts = TimeSeries(
            name='test_ts',
            data=list(range(10)),
            unit='units',
            starting_time=0.0,
            rate=10.0
        )
        epochs.add_interval(start_time=-1.0, stop_time=0.3, timeseries=ts)

        ts_ref = epochs[0].loc[0]['timeseries'][0]
        self.assertEqual((ts_ref.idx_start, ts_ref.count), (0, 3))
        self.assertTrue(ts_ref.isvalid())

    def test_add_interval_starting_after_last_sample_is_empty(self):
        """An interval that starts after the last sample selects nothing, whatever the time layout"""
        epochs = TimeIntervals(name='test_epochs')
        timeseries = (
            TimeSeries(name='rate_ts', data=list(range(10)), unit='units', starting_time=0.0, rate=10.0),
            TimeSeries(name='timestamps_ts', data=list(range(10)), unit='units',
                       timestamps=[i / 10.0 for i in range(10)]),
        )
        for ts in timeseries:
            epochs.add_interval(start_time=0.95, stop_time=1.5, timeseries=ts)

        rows = epochs[:]
        for row in range(len(timeseries)):
            ts_ref = rows.loc[row]['timeseries'][0]
            self.assertTrue(ts_ref.isvalid())
            self.assertEqual((ts_ref.idx_start, ts_ref.count), (9, 0))

    def test_add_interval_multiple_timeseries(self):
        """Test adding interval with multiple TimeSeries"""
        epochs = TimeIntervals(name='test_epochs')
        ts1 = TimeSeries(
            name='test_ts1',
            data=list(range(100)),
            unit='units',
            timestamps=np.linspace(0, 10, 100)
        )
        ts2 = TimeSeries(
            name='test_ts2',
            data=list(range(50)),
            unit='units',
            starting_time=0.0,
            rate=5.0
        )
        epochs.add_interval(start_time=2.0, stop_time=4.0, timeseries=[ts1, ts2])
        row = epochs[0]
        self.assertEqual(len(row.loc[0]['timeseries']), 2)
        ts1_ref = row.loc[0]['timeseries'][0]
        ts2_ref = row.loc[0]['timeseries'][1]
        self.assertEqual(ts1_ref.idx_start, 20)
        self.assertEqual(ts1_ref.count, 20)
        self.assertEqual(ts2_ref.idx_start, 10)
        self.assertEqual(ts2_ref.count, 10)

    def test_add_interval_timeseries_missing_timing(self):
        """Test error when TimeSeries has neither timestamps nor starting_time/rate"""
        epochs = TimeIntervals(name='test_epochs')
        ts = TimeSeries(
            name='test_ts',
            data=list(range(100)),
            unit='units',
            timestamps=np.linspace(0, 10, 100)
        )
        ts.fields['timestamps'] = None  # remove timestamps to trigger error 
        msg = "TimeSeries object must have timestamps or starting_time and rate"
        with self.assertRaisesWith(ValueError, msg):
            epochs.add_interval(start_time=2.0, stop_time=4.0, timeseries=ts)

    def test_no_tags(self):
        nwbfile = NWBFile("a file with header data", "NB123A", datetime(1970, 1, 1, tzinfo=tz.tzutc()))
        df = self.get_dataframe()
        for i, row in df.iterrows():
            nwbfile.add_epoch(start_time=row['start_time'], stop_time=row['stop_time'])

    def test_from_dataframe(self):
        df = pd.DataFrame({'start_time': [1., 2., 3.], 'stop_time': [2., 3., 4.], 'label': ['a', 'b', 'c']},
                          columns=('start_time', 'stop_time', 'label'))
        ti = TimeIntervals.from_dataframe(df, name='ti_name')

        self.assertEqual(ti.colnames, ('start_time', 'stop_time', 'label'))
        self.assertEqual(ti.columns[0].data, [1.0, 2.0, 3.0])
        self.assertEqual(ti.columns[2].data, ['a', 'b', 'c'])

    def test_from_dataframe_missing_required_cols(self):
        df = pd.DataFrame({'start_time': [1., 2., 3.], 'label': ['a', 'b', 'c']})
        with self.assertRaises(ValueError):
            TimeIntervals.from_dataframe(df, name='ti_name')

    def test_from_dataframe_missing_supplied_col(self):
        df = pd.DataFrame({'start_time': [1., 2., 3.], 'stop_time': [2., 3., 4.], 'label': ['a', 'b', 'c']})
        with self.assertRaises(ValueError):
            TimeIntervals.from_dataframe(df, name='ti_name', columns=[{'name': 'not there'}])

    def test_get_starting_time(self):
        """Test get_starting_time returns the earliest start time"""
        ti = TimeIntervals(name='ti_name')
        ti.add_interval(start_time=5.0, stop_time=10.0)
        ti.add_interval(start_time=2.0, stop_time=7.0)
        ti.add_interval(start_time=8.0, stop_time=12.0)
        self.assertEqual(ti.get_starting_time(), 2.0)

    def test_get_starting_time_empty_table(self):
        """Test get_starting_time returns None for empty table"""
        ti = TimeIntervals(name='ti_name')
        self.assertIsNone(ti.get_starting_time())

    def test_get_starting_time_single_interval(self):
        """Test get_starting_time with single interval"""
        ti = TimeIntervals(name='ti_name')
        ti.add_interval(start_time=3.5, stop_time=7.5)
        self.assertEqual(ti.get_starting_time(), 3.5)

    def test_get_duration(self):
        """Test get_duration returns span from earliest start to latest stop"""
        ti = TimeIntervals(name='ti_name')
        ti.add_interval(start_time=2.0, stop_time=5.0)
        ti.add_interval(start_time=7.0, stop_time=10.0)
        ti.add_interval(start_time=12.0, stop_time=18.0)
        # Duration from earliest start (2.0) to latest stop (18.0) = 16.0
        self.assertEqual(ti.get_duration(), 16.0)

    def test_get_duration_empty_table(self):
        """Test get_duration returns None for empty table"""
        ti = TimeIntervals(name='ti_name')
        self.assertIsNone(ti.get_duration())

    def test_get_duration_single_interval(self):
        """Test get_duration with single interval"""
        ti = TimeIntervals(name='ti_name')
        ti.add_interval(start_time=5.0, stop_time=10.0)
        # Duration: 10.0 - 5.0 = 5.0
        self.assertEqual(ti.get_duration(), 5.0)
