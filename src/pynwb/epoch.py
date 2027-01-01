from bisect import bisect_left
from math import ceil

import numpy as np

from hdmf.data_utils import DataIO
from hdmf.common import DynamicTable
from hdmf.utils import docval, getargs, popargs, get_docval, AllowPositional

from . import register_class, CORE_NAMESPACE
from .base import TimeSeries, TimeSeriesReferenceVectorData, TimeSeriesReference

__all__ = ['TimeIntervals']

@register_class('TimeIntervals', CORE_NAMESPACE)
class TimeIntervals(DynamicTable):
    """
    Table for storing Epoch data
    """

    __defaultname__ = 'epochs'

    __columns__ = (
        {'name': 'start_time', 'description': 'Start time of epoch, in seconds', 'required': True},
        {'name': 'stop_time', 'description': 'Stop time of epoch, in seconds', 'required': True},
        {'name': 'tags', 'description': 'user-defined tags', 'index': True},
        {'name': 'timeseries', 'description': 'index into a TimeSeries object',
         'index': True, 'class': TimeSeriesReferenceVectorData}
    )

    @docval({'name': 'name', 'type': str, 'doc': 'name of this TimeIntervals'},  # required
            {'name': 'description', 'type': str, 'doc': 'Description of this TimeIntervals',
             'default': "experimental intervals"},
            *get_docval(DynamicTable.__init__, 'id', 'columns', 'colnames', 'target_tables', 'meanings_tables'),
            allow_positional=AllowPositional.WARNING,)
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

    @docval({'name': 'start_time', 'type': float, 'doc': 'Start time of epoch, in seconds'},
            {'name': 'stop_time', 'type': float, 'doc': 'Stop time of epoch, in seconds'},
            {'name': 'tags', 'type': (str, list, tuple), 'doc': 'user-defined tags used throughout time intervals',
             'default': None},
            {'name': 'timeseries', 'type': (list, tuple, TimeSeries), 'doc': 'the TimeSeries this epoch applies to',
             'default': None},
            allow_extra=True)
    def add_interval(self, **kwargs):
        tags, timeseries = popargs('tags', 'timeseries', kwargs)
        start_time, stop_time = getargs('start_time', 'stop_time', kwargs)
        rkwargs = dict(kwargs)
        if tags is not None:
            if isinstance(tags, str):
                tags = [s.strip() for s in tags.split(",") if s.strip()]
            rkwargs['tags'] = tags
        if not (timeseries is None or (isinstance(timeseries, (tuple, list)) and len(timeseries) == 0)):
            # Only an interval that has to be turned into a reference needs a sane order. Files in
            # the wild contain trials that stop before they start, and those have no reference to
            # compute, so they keep the behaviour they had before.
            if stop_time < start_time:
                raise ValueError("stop_time (%s) must not be earlier than start_time (%s)" % (stop_time, start_time))
            if isinstance(timeseries, TimeSeries):
                timeseries = [timeseries]
            tmp = list()
            for ts in timeseries:
                idx_start, count = self.__calculate_idx_count(start_time, stop_time, ts)
                tmp.append(TimeSeriesReference(idx_start, count, ts))
            timeseries = tmp
            rkwargs['timeseries'] = timeseries
        return super().add_row(**rkwargs)

    @staticmethod
    def __bisect_left_rate(time, starting_time, rate, num_samples):
        """Index of the first sample at or after ``time`` for a TimeSeries with a regular rate.

        The candidate comes from the product, and is then corrected against the sample times
        themselves, ``starting_time + i / rate``. That correction is what makes it exact: the
        product loses precision when ``starting_time`` is large, as it is when it holds a Unix
        time, and no fixed tolerance covers both that case and the small one.
        """
        if rate == 0:
            return 0
        idx = max(int(ceil((time - starting_time) * rate)), 0)
        if num_samples is not None:
            idx = min(idx, num_samples)
        while idx > 0 and (idx - 1) / rate + starting_time >= time:
            idx -= 1
        while (num_samples is None or idx < num_samples) and idx / rate + starting_time < time:
            idx += 1
        return idx

    def __calculate_idx_count(self, start_time, stop_time, ts_data):
        if isinstance(ts_data.timestamps, DataIO):
            ts_timestamps = ts_data.timestamps.data
            ts_starting_time = ts_data.starting_time
            ts_rate = ts_data.rate
        else:
            ts = ts_data
            ts_timestamps = ts.timestamps
            ts_starting_time = ts.starting_time
            ts_rate = ts.rate
        if ts_starting_time is not None and ts_rate is not None:
            # Sample i sits at ts_starting_time + i/ts_rate. The first sample inside the interval is
            # the first one at or after start_time, and the end is exclusive, which is what the
            # timestamps branch below gets from bisect_left. Truncating the product instead would
            # include a sample just before start_time (0.95 s at 10 Hz gives 9.5 -> 9) and drop one
            # just before stop_time.
            num_samples = ts_data.num_samples
            start_idx = self.__bisect_left_rate(start_time, ts_starting_time, ts_rate, num_samples)
            stop_idx = self.__bisect_left_rate(stop_time, ts_starting_time, ts_rate, num_samples)
        elif ts_timestamps is not None and len(ts_timestamps) > 0:
            timestamps = ts_timestamps
            start_idx = bisect_left(timestamps, start_time)
            stop_idx = bisect_left(timestamps, stop_time)
        else:
            raise ValueError("TimeSeries object must have timestamps or starting_time and rate")
        # An interval may reach outside the TimeSeries. The reference must still be valid for the data:
        # TimeSeriesReference.isvalid() rejects a negative idx_start, a negative count, and
        # idx_start + count > num_samples.
        num_samples = ts_data.num_samples
        start = max(0, start_idx)
        stop = max(start, stop_idx)
        if num_samples is not None:
            start = min(start, num_samples)
            stop = min(stop, num_samples)
        count = stop - start
        idx_start = min(start, max(0, num_samples - 1)) if num_samples is not None and num_samples > 0 else start
        return int(idx_start), int(count)

    def get_starting_time(self):
        """
        Get the earliest start time across all intervals in this TimeIntervals table.

        Returns
        -------
        float or None
            The earliest start time in seconds, or None if the table is empty.
        """
        if len(self) == 0:
            return None
        # NOTE: Could be optimized to self['start_time'].data[0] if intervals are guaranteed sorted
        return float(np.min(self['start_time'].data[:]))

    def get_duration(self):
        """
        Get the total duration from the earliest start time to the latest stop time.

        Returns
        -------
        float or None
            The duration in seconds, or None if the table is empty.

        Notes
        -----
        The duration represents the time span from the earliest interval start to the
        latest interval stop, not the sum of individual interval durations.
        """
        if len(self) == 0:
            return None
        starting_time = self.get_starting_time()
        # NOTE: Could be optimized to self['stop_time'].data[-1] if intervals are guaranteed sorted
        stopping_time = float(np.max(self['stop_time'].data[:]))
        return stopping_time - starting_time
