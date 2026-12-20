from warnings import warn
from abc import ABC
from typing import NamedTuple

import numpy as np

from hdmf.utils import docval, popargs_to_dict, get_docval, popargs
from hdmf.common import DynamicTable, VectorData
from hdmf.utils import get_data_shape, AllowPositional

from . import register_class, CORE_NAMESPACE
from .core import NWBDataInterface, MultiContainerInterface, NWBData


__all__ = [
    'ProcessingModule',
    'TimeSeries',
    'BaseImage',
    'ExternalImage',
    'Image',
    'ImageReferences',
    'Images',
    'TimeSeriesReferenceVectorData',
    'TimeSeriesReference'
]


def _get_num_samples(data):
    """Return the length of the first dimension of ``data``, or None if it cannot be determined.

    The shape is read without loading the data, so out-of-core iterators of unknown length yield None.
    """
    shape = get_data_shape(data, strict_no_data_load=True)
    if shape is None or len(shape) == 0:
        return None
    return shape[0]


@register_class('ProcessingModule', CORE_NAMESPACE)
class ProcessingModule(MultiContainerInterface):
    """ Processing module. This is a container for one or more containers
        that provide data at intermediate levels of analysis

        ProcessingModules should be created through calls to NWB.create_module().
        They should not be instantiated directly
    """

    __nwbfields__ = ('description',)

    __clsconf__ = {
            'attr': 'data_interfaces',
            'add': 'add',
            'type': (NWBDataInterface, DynamicTable),
            'get': 'get'
    }

    @docval({'name': 'name', 'type': str, 'doc': 'The name of this processing module'},
            {'name': 'description', 'type': str, 'doc': 'Description of this processing module'},
            {'name': 'data_interfaces', 'type': (list, tuple, dict),
             'doc': 'NWBDataInterfaces that belong to this ProcessingModule', 'default': None},
             allow_positional=AllowPositional.WARNING,)
    def __init__(self, **kwargs):
        description, data_interfaces = popargs("description", "data_interfaces", kwargs)
        super().__init__(**kwargs)
        self.description = description
        self.data_interfaces = data_interfaces

    @property
    def containers(self):
        return self.data_interfaces

    def __len__(self):
        """Get the number of data interfaces in this ProcessingModule.

        Returns
        -------
        int
            Number of data interfaces
        """
        return len(self.data_interfaces)

    def keys(self):
        """Get the names of data interfaces in this ProcessingModule.

        Returns
        -------
        KeysView
            View of interface names
        """
        return self.data_interfaces.keys()

    def values(self):
        """Get the data interfaces in this ProcessingModule.

        Returns
        -------
        ValuesView
            View of interfaces
        """
        return self.data_interfaces.values()

    def items(self):
        """Get the (name, interface) pairs in this ProcessingModule.

        Returns
        -------
        ItemsView
            View of (name, interface) pairs
        """
        return self.data_interfaces.items()


@register_class('TimeSeries', CORE_NAMESPACE)
class TimeSeries(NWBDataInterface):
    """A generic base class for time series data"""
    __nwbfields__ = ("comments",
                     "description",
                     "data",
                     "resolution",
                     "conversion",
                     "offset",
                     "unit",
                     "timestamps",
                     "timestamps_unit",
                     "interval",
                     "starting_time",
                     "rate",
                     "starting_time_unit",
                     "control",
                     "control_description",
                     "continuity")

    __time_unit = "seconds"

    # values used when a TimeSeries is read and missing required fields
    DEFAULT_DATA = np.ndarray(shape=(0, ), dtype=np.uint8)
    DEFAULT_UNIT = 'unknown'

    DEFAULT_RESOLUTION = -1.0
    DEFAULT_CONVERSION = 1.0
    DEFAULT_OFFSET = 0.0

    @docval({'name': 'name', 'type': str, 'doc': 'The name of this TimeSeries dataset'},  # required
            {'name': 'data', 'type': ('array_data', 'data', 'TimeSeries'),
             'doc': ('The data values. The first dimension must be time. '
                     'Can also store binary data, e.g., image frames')},
            {'name': 'unit', 'type': str, 'doc': 'The base unit of measurement (should be SI unit)'},
            {'name': 'resolution', 'type': float,
             'doc': 'The smallest meaningful difference (in specified unit) between values in data',
             'default': DEFAULT_RESOLUTION},
            {'name': 'conversion', 'type': float,
             'doc': 'Scalar to multiply each element in data to convert it to the specified unit. '
                    'Defaults to 1.0 when not specified.',
             'default': None},
            {
                'name': 'offset',
                'type': float,
                'doc': (
                    "Scalar to add to each element in the data scaled by 'conversion' to finish converting it to the "
                    "specified unit. Defaults to 0.0 when not specified."
                    ),
                'default': None
            },
            {'name': 'timestamps', 'type': ('array_data', 'data', 'TimeSeries'), 'shape': (None,),
             'doc': 'Timestamps for samples stored in data', 'default': None},
            {'name': 'starting_time', 'type': float, 'doc': 'The timestamp of the first sample', 'default': None},
            {'name': 'rate', 'type': float, 'doc': 'Sampling rate in Hz', 'default': None},

            {'name': 'comments', 'type': str, 'doc': 'Human-readable comments about this TimeSeries dataset',
             'default': 'no comments'},
            {'name': 'description', 'type': str, 'doc': 'Description of this TimeSeries dataset',
             'default': 'no description'},
            {'name': 'control', 'type': ('array_data', 'data'),
             'doc': 'Numerical labels that apply to each element in data', 'default': None},
            {'name': 'control_description', 'type': ('array_data', 'data'), 'doc': 'Description of each control value',
             'default': None},
            {'name': 'continuity', 'type': str, 'default': None, 'enum': ["continuous", "instantaneous", "step"],
             'doc': 'Optionally describe the continuity of the data. Can be "continuous", "instantaneous", or '
                    '"step". For example, a voltage trace would be "continuous", because samples are recorded from '
                    'a continuous process. An array of lick times would be "instantaneous", because the data '
                    'represents distinct moments in time. Times of image presentations would be "step" because the '
                    'picture remains the same until the next time-point. This field is optional, but is useful in '
                    'providing information about the underlying data. It may inform the way this data is '
                    'interpreted, the way it is visualized, and what analysis methods are applicable. '
                    'For storing instantaneous event information, it is recommended to use an EventsTable instead '
                    'of a TimeSeries with continuity set to "instantaneous".'},
              allow_positional=AllowPositional.WARNING,)
    def __init__(self, **kwargs):
        """Create a TimeSeries object
        """
        keys_to_set = ("starting_time",
                       "rate",
                       "resolution",
                       "comments",
                       "description",
                       "conversion",
                       "offset",
                       "unit",
                       "control",
                       "control_description",
                       "continuity")
        args_to_set = popargs_to_dict(keys_to_set, kwargs)
        if args_to_set["conversion"] is None:
            args_to_set["conversion"] = self.DEFAULT_CONVERSION
        if args_to_set["offset"] is None:
            args_to_set["offset"] = self.DEFAULT_OFFSET
        keys_to_process = ("data", "timestamps")  # these are properties and cannot be set with setattr
        args_to_process = popargs_to_dict(keys_to_process, kwargs)
        super().__init__(**kwargs)

        for key, val in args_to_set.items():
            setattr(self, key, val)

        data = args_to_process['data']
        self.fields['data'] = data
        if isinstance(data, TimeSeries):
            data.__add_link('data_link', self)

        timestamps = args_to_process['timestamps']
        if timestamps is not None:
            if self.rate is not None:
                self._error_on_new_warn_on_construct(
                    error_msg='Specifying rate and timestamps is not supported.'
                )
            if self.starting_time is not None:
                self._error_on_new_warn_on_construct(
                    error_msg='Specifying starting_time and timestamps is not supported.'
                )
            self.fields['timestamps'] = timestamps
            self.timestamps_unit = self.__time_unit
            self.interval = 1
            if isinstance(timestamps, TimeSeries):
                timestamps.__add_link('timestamp_link', self)
        elif self.rate is not None:
            if self.rate < 0:
                self._error_on_new_warn_on_construct(
                    error_msg='Rate must not be a negative value.'
                )
            elif self.rate == 0.0:
                data_shape = get_data_shape(data)
                # the length of data is not known, e.g., for a DataChunkIterator over a generator
                if data_shape is not None and data_shape[0] is not None and data_shape[0] > 1:
                    warn('Timeseries has a rate of 0.0 Hz, but the length of the data is greater than 1.')
            if self.starting_time is None:  # override default if rate is provided but not starting time
                self.starting_time = 0.0
            self.starting_time_unit = self.__time_unit
        else:
            raise TypeError("either 'timestamps' or 'rate' must be specified")

        error_msg = self._check_time_series_dimension()
        if error_msg:
            self._error_on_new_warn_on_construct(error_msg=error_msg)

    def _check_time_series_dimension(self):
        """Check that the 0th dimension of data equals the length of timestamps, when applicable.
        """
        if self.timestamps is None:
            return

        data_shape = get_data_shape(data=self.fields["data"], strict_no_data_load=True)
        timestamps_shape = get_data_shape(data=self.fields["timestamps"], strict_no_data_load=True)

        # skip check if shape of data or timestamps cannot be computed
        if data_shape is None or timestamps_shape is None:
            return

        # skip check if length of the first dimension is not known
        if data_shape[0] is None or timestamps_shape[0] is None:
            return

        if data_shape[0] == timestamps_shape[0]:
            return

        return (
            "%s '%s': Length of data does not match length of timestamps. Your data may be transposed. "
            "Time should be on the 0th dimension" % (self.__class__.__name__, self.name)
        )

    def _check_conversion_and_offset(self, name, unit, conversion, offset, channel_conversion=None):
        """Warn when a subtype that fixes the unit of its data is created without a conversion or offset."""
        missing = []
        if conversion is None and channel_conversion is None:
            missing.append("conversion")
        if offset is None:
            missing.append("offset")
        if missing and not self._in_construct_mode:
            missing_str = " and ".join(missing)
            warn(
                f"{self.__class__.__name__} '{name}': {missing_str} not specified. Data in '{unit}' is computed "
                f"as data * conversion + offset, so leaving {missing_str} unspecified claims that the values in "
                f"data are already in '{unit}'. This will raise an error in PyNWB 4.4.0. Specify the "
                f"{missing_str} to remove this warning."
            )

    @property
    def num_samples(self):
        ''' Tries to return the number of data samples. If this cannot be assessed, returns None.
        '''

        def unknown_length_warning(attr):
            return f'The length of the {attr} attribute on this TimeSeries (named: {self.name}) ' \
                   'could not be determined'

        num_samples = _get_num_samples(self.data)
        if num_samples is not None:
            return num_samples
        warn(unknown_length_warning('data'), UserWarning)

        num_samples = _get_num_samples(self.timestamps)
        if num_samples is not None:
            return num_samples
        if self.rate is None and self.starting_time is None:
            warn(unknown_length_warning('timestamps'), UserWarning)

        return None

    @property
    def data(self):
        if isinstance(self.fields['data'], TimeSeries):
            return self.fields['data'].data
        else:
            return self.fields['data']

    @property
    def data_link(self):
        return self.__get_links('data_link')

    @property
    def timestamps(self):
        if 'timestamps' not in self.fields:
            return None
        if isinstance(self.fields['timestamps'], TimeSeries):
            return self.fields['timestamps'].timestamps
        else:
            return self.fields['timestamps']

    @property
    def timestamp_link(self):
        return self.__get_links('timestamp_link')

    def __get_links(self, links):
        ret = self.fields.get(links, list())
        ret = set(ret)
        return ret

    def __add_link(self, links_key, link):
        self.fields.setdefault(links_key, list()).append(link)

    def _generate_field_html(self, key, value, level, access_code):
        def find_location_in_memory_nwbfile(current_location: str, neurodata_object) -> str:
            """
            Method for determining the location of a neurodata object within an in-memory NWBFile object. Adapted from
            neuroconv package.
            """
            parent = neurodata_object.parent
            if parent is None:
                return neurodata_object.name + "/" + current_location
            elif parent.name == 'root':
                # Items in defined top-level places like acquisition, intervals, etc. do not act as 'containers'
                # in that they do not set the `.parent` attribute; ask if object is in their in-memory dictionaries
                # instead
                for parent_field_name, parent_field_value in parent.fields.items():
                    if isinstance(parent_field_value, dict) and neurodata_object.name in parent_field_value:
                        return parent_field_name + "/" + neurodata_object.name + "/" + current_location
                return neurodata_object.name + "/" + current_location
            return find_location_in_memory_nwbfile(
                current_location=neurodata_object.name + "/" + current_location, neurodata_object=parent
            )

        # reassign value if linked timestamp or linked data to avoid recursion error
        if key in ['timestamps', 'data'] and isinstance(value, TimeSeries):
            path_to_linked_object = find_location_in_memory_nwbfile(key, value)
            if key == 'timestamps':
                value = value.timestamps
            elif key == 'data':
                value = value.data
            key = f'{key} (link to {path_to_linked_object})'

        if key in ['timestamp_link', 'data_link']:
            linked_key = 'timestamps' if key == 'timestamp_link' else 'data'
            value = [find_location_in_memory_nwbfile(linked_key, v) for v in value]

        return super()._generate_field_html(key, value, level, access_code)

    @property
    def time_unit(self):
        return self.__time_unit

    def get_timestamps(self):
        """
        Get the timestamps of this TimeSeries. If timestamps are not stored in this TimeSeries, generate timestamps.

        Raises a ValueError if timestamps must be generated but the number of samples in data cannot be determined.
        """
        if self.fields.get('timestamps') is not None:
            return self.timestamps
        num_samples = _get_num_samples(self.data)
        if num_samples is None:
            raise ValueError("%s '%s': Cannot generate timestamps because the number of samples in data could not "
                             "be determined." % (self.__class__.__name__, self.name))
        return np.arange(num_samples) / self.rate + self.starting_time

    def get_starting_time(self):
        """
        Get the starting time of this TimeSeries in seconds.

        Returns
        -------
        float or None
            The starting time in seconds, or None if no starting time is defined
            and there is no data.
        """
        if self.starting_time is not None:
            return self.starting_time
        elif self.num_samples is not None and self.num_samples > 0:
            return float(self.timestamps[0])
        else:
            # No starting_time defined and no data (e.g., empty timestamps-based TimeSeries)
            return None

    def get_duration(self):
        """
        Get the duration of this TimeSeries in seconds.

        Returns the time span from the first sample to the last sample.
        For a single sample or empty TimeSeries with a defined starting_time, returns 0.

        Returns
        -------
        float or None
            The duration in seconds, or None if the TimeSeries has no data and
            no starting_time defined.

        Notes
        -----
        For rate-based TimeSeries: duration = (n - 1) / rate
        For timestamp-based TimeSeries: duration = timestamps[-1] - timestamps[0]

        The duration represents the time span between sample times, not the total
        recording time. If you need to account for the last sample's duration
        (e.g., for continuous recordings), add 1/rate manually.
        """
        if self.num_samples is None or self.num_samples == 0:
            # Empty TimeSeries with a starting_time has duration 0
            if self.starting_time is not None:
                return 0.0
            return None

        if self.num_samples == 1:
            return 0.0

        if self.fields.get('timestamps') is not None:
            timestamps = self.timestamps
            return float(timestamps[-1] - timestamps[0])
        else:
            # Rate-based
            return (self.num_samples - 1) / self.rate

    def get_data_in_units(self):
        """
        Get the data of this TimeSeries in the specified unit of measurement, applying the conversion factor and offset:

        .. math::
            out = data * conversion + offset

        If the field 'channel_conversion' is present, the conversion factor for each channel is additionally applied
        to each channel:

        .. math::
            out_{channel} = data * conversion * conversion_{channel} + offset

        NOTE: This will read the entire dataset into memory.

        Returns
        -------
        :class:`numpy.ndarray`

        """
        if "channel_conversion" in self.fields:
            scale_factor = self.conversion * self.channel_conversion
        else:
            scale_factor = self.conversion
        return np.asarray(self.data) * scale_factor + self.offset


@register_class('BaseImage', CORE_NAMESPACE)
class BaseImage(NWBData, ABC):
    """
    An abstract base type for image data. Parent type for Image and ExternalImage types.
    """
    __nwbfields__ = ('description', )

    @docval({'name': 'name', 'type': str, 'doc': 'The name of the image'},
            {'name': 'data', 'type': None, 'doc': 'The image data (any type) as specified by a subclass.'},
            {'name': 'description', 'type': str, 'doc': 'Description of the image', 'default': None},
            allow_positional=AllowPositional.WARNING,)
    def __init__(self, **kwargs):
        description = kwargs.pop('description')
        super().__init__(**kwargs)

        self.description = description


@register_class('Image', CORE_NAMESPACE)
class Image(BaseImage):
    """
    A base type for storing image data directly. Shape can be 2-D (x, y), or 3-D where the
    third dimension can have three or four elements, e.g. (x, y, (r, g, b)) or
    (x, y, (r, g, b, a)).
    """
    __nwbfields__ = ('resolution', )

    @docval(*get_docval(BaseImage.__init__, 'name'),
            {'name': 'data', 'type': ('array_data', 'data'),
             'doc': 'Data of image. Shape can be (x, y), (x, y, 3), or (x, y, 4).',
             'shape': ((None, None), (None, None, 3), (None, None, 4))},
            {'name': 'resolution', 'type': float, 'doc': 'pixels / cm', 'default': None},
            *get_docval(BaseImage.__init__, 'description'),
            allow_positional=AllowPositional.WARNING,)
    def __init__(self, **kwargs):
        resolution = kwargs.pop('resolution')
        super().__init__(**kwargs)

        self.resolution = resolution


@register_class('ExternalImage', CORE_NAMESPACE)
class ExternalImage(BaseImage):
    """
    A type for referencing an external image file.
    """
    __nwbfields__ = ('image_format', 'image_mode')

    @docval(*get_docval(BaseImage.__init__, 'name'),
            {'name': 'data', 'type': str, 'doc': 'Path or URL to the external image file.'},
            *get_docval(BaseImage.__init__, 'description'),
            {
                'name': 'image_format',
                'type': str,
                'doc': (
                    'Common name of the image file format. Only widely readable, open file formats are allowed.'
                    'Allowed values are "PNG", "JPEG", and "GIF".'
                ),
                'enum': ['PNG', 'JPEG', 'GIF'],
            },
            {
                'name': 'image_mode',
                'type': str,
                'doc': 'Image mode (color mode) of the image, e.g., "RGB", "RGBA", "grayscale", and "LA".',
                'default': None,
            },
            allow_positional=AllowPositional.WARNING,)
    def __init__(self, **kwargs):
        image_format = kwargs.pop('image_format')
        image_mode = kwargs.pop('image_mode')
        super().__init__(**kwargs)

        self.image_format = image_format
        self.image_mode = image_mode


@register_class('ImageReferences', CORE_NAMESPACE)
class ImageReferences(NWBData):
    """
    Ordered dataset of references to Image objects.
    """
    __nwbfields__ = ('data', )

    @docval({'name': 'name', 'type': str, 'doc': 'The name of this ImageReferences object.'},
            {'name': 'data', 'type': 'array_data', 'doc': 'The images in order.'},
            allow_positional=AllowPositional.WARNING,)
    def __init__(self, **kwargs):
        for image in kwargs['data']:
            assert isinstance(image, BaseImage), \
                "Images used in ImageReferences must have type BaseImage, not %s" % type(image)
        super().__init__(**kwargs)


@register_class('Images', CORE_NAMESPACE)
class Images(MultiContainerInterface):
    """An collection of images with an optional way to specify the order of the images
    using the "order_of_images" dataset. An order must be specified if the images are
    referenced by index, e.g., from an IndexSeries.
    """

    __nwbfields__ = ('description',
                     {'name': 'order_of_images', 'child': True, 'required_name': 'order_of_images'})

    __clsconf__ = {
        'attr': 'images',
        'add': 'add_image',
        'type': BaseImage,
        'get': 'get_image',
        'create': 'create_image'
    }

    @docval({'name': 'name', 'type': str, 'doc': 'The name of this set of images'},
            {'name': 'images', 'type': 'array_data', 'doc': 'image objects', 'default': None},
            {'name': 'description', 'type': str, 'doc': 'description of images', 'default': 'no description'},
            {'name': 'order_of_images', 'type': ImageReferences,
             'doc': 'Ordered dataset of references to BaseImage objects stored in the parent group.', 'default': None},
             allow_positional=AllowPositional.WARNING,)
    def __init__(self, **kwargs):

        args_to_set = popargs_to_dict(("description", "images", "order_of_images"), kwargs)
        super().__init__(**kwargs)
        for key, val in args_to_set.items():
            setattr(self, key, val)


class TimeSeriesReference(NamedTuple):
    """
    Class used to represent data values of a :py:class:`~pynwb.base.TimeSeriesReferenceVectorData`
    This is a ``typing.NamedTuple`` type with predefined tuple components
    :py:meth:`~pynwb.base.TimeSeriesReference.idx_start`, :py:meth:`~pynwb.base.TimeSeriesReference.count`, and
    :py:meth:`~pynwb.base.TimeSeriesReference.timeseries`.

    :cvar idx_start:
    :cvar count:
    :cvar timeseries:
    """
    idx_start: int
    """Start index in time for the timeseries"""

    count: int
    """Number of timesteps to be selected starting from :py:meth:`~pynwb.base.TimeSeriesReference.idx_start`"""

    timeseries: TimeSeries
    """The :py:class:`~pynwb.base.TimeSeries` object the TimeSeriesReference applies to"""

    def check_types(self):
        """
        Helper function to check correct types for :py:meth:`~pynwb.base.TimeSeriesReference.idx_start`,
        :py:meth:`~pynwb.base.TimeSeriesReference.count`, and :py:meth:`~pynwb.base.TimeSeriesReference.timeseries`.

        This function is usually used in the try/except block to check for `TypeError` raised by the function.

        See also :py:meth:`~pynwb.base.TimeSeriesReference.isvalid` to check both validity of types and the
        reference itself.

        :returns: True if successful. If unsuccessful `TypeError` is raised.

        :raises TypeError: If one of the fields does not match the expected type
        """
        if not isinstance(self.idx_start, (int, np.integer)):
            raise TypeError("idx_start must be an integer not %s" % str(type(self.idx_start)))
        if not isinstance(self.count, (int, np.integer)):
            raise TypeError("count must be an integer %s" % str(type(self.count)))
        if not isinstance(self.timeseries, TimeSeries):
            raise TypeError("timeseries must be of type TimeSeries. %s" % str(type(self.timeseries)))
        return True

    def isvalid(self):
        """
        Check whether the reference is valid. Setting :py:meth:`~pynwb.base.TimeSeriesReference.idx_start` and
        :py:meth:`~pynwb.base.TimeSeriesReference.count` to -1 is used to indicate invalid references. This is
        useful to allow for missing data in :py:class:`~pynwb.base.TimeSeriesReferenceVectorData`

        :returns: True if the selection is valid. Returns False if both
            :py:meth:`~pynwb.base.TimeSeriesReference.idx_start` and :py:meth:`~pynwb.base.TimeSeriesReference.count`
            are negative. Raises `IndexError` in case the indices are bad.

        :raises IndexError: If the combination of :py:meth:`~pynwb.base.TimeSeriesReference.idx_start` and
            :py:meth:`~pynwb.base.TimeSeriesReference.count` are not valid for the given timeseries.

        :raises TypeError: If one of the fields does not match the expected type
        """
        # Check types first
        self.check_types()
        # Check for none-type selection
        if self.idx_start < 0 and self.count < 0:
            return False
        num_samples = self.timeseries.num_samples
        if num_samples is not None:
            if self.idx_start >= num_samples or self.idx_start < 0:
                raise IndexError("'idx_start' %i out of range for timeseries '%s'" %
                                 (self.idx_start, self.timeseries.name))
            if self.count < 0:
                raise IndexError("'count' %i invalid. 'count' must be positive" % self.count)
            if (self.idx_start + self.count) > num_samples:
                raise IndexError("'idx_start + count' out of range for timeseries '%s'" % self.timeseries.name)
        return True

    @property
    def timestamps(self):
        """
        Get the floating point timestamp offsets in seconds from the timeseries that correspond to the array.
        These are either loaded directly from the :py:meth:`~pynwb.base.TimeSeriesReference.timeseries`
        timestamps or calculated from the starting time and sampling rate.


        :raises IndexError: If the combination of :py:meth:`~pynwb.base.TimeSeriesReference.idx_start` and
            :py:meth:`~pynwb.base.TimeSeriesReference.count` are not valid for the given timeseries.

        :raises TypeError: If one of the fields does not match the expected type

        :returns: Array with the timestamps.
        """
        # isvalid will be False only if both idx_start and count are negative. Otherwise well get errors or be True.
        if not self.isvalid():
            return None
        # load the data from the timestamps
        elif self.timeseries.timestamps is not None:
            return self.timeseries.timestamps[self.idx_start: (self.idx_start + self.count)]
        # construct the timestamps from the starting_time and rate
        else:
            sample_indices = self.idx_start + np.arange(self.count)
            return sample_indices / self.timeseries.rate + self.timeseries.starting_time

    @property
    def data(self):
        """
        Get the selected data values. This is a convenience function to slice data from the
        :py:meth:`~pynwb.base.TimeSeriesReference.timeseries` based on the given
        :py:meth:`~pynwb.base.TimeSeriesReference.idx_start` and
        :py:meth:`~pynwb.base.TimeSeriesReference.count`

        :raises IndexError: If the combination of :py:meth:`~pynwb.base.TimeSeriesReference.idx_start` and
            :py:meth:`~pynwb.base.TimeSeriesReference.count` are not valid for the given timeseries.

        :raises TypeError: If one of the fields does not match the expected type

        :returns: Result of ``self.timeseries.data[self.idx_start: (self.idx_start + self.count)]``. Returns
            None in case the reference is invalid (i.e., if both :py:meth:`~pynwb.base.TimeSeriesReference.idx_start`
            and :py:meth:`~pynwb.base.TimeSeriesReference.count` are negative.
        """
        # isvalid will be False only if both idx_start and count are negative. Otherwise well get errors or be True.
        if not self.isvalid():
            return None
        # load the data from the timeseries
        return self.timeseries.data[self.idx_start: (self.idx_start + self.count)]

    @classmethod
    @docval({'name': 'timeseries', 'type': TimeSeries, 'doc': 'the timeseries object to reference.'})
    def empty(cls, timeseries):
        """
        Creates an empty TimeSeriesReference object to represent missing data.

        When missing data needs to be represented, NWB defines ``None`` for the complex data type ``(idx_start,
        count, TimeSeries)`` as (-1, -1, TimeSeries) for storage. The exact timeseries object will technically not
        matter since the empty reference is a way of indicating a NaN value in a
        :py:class:`~pynwb.base.TimeSeriesReferenceVectorData` column.

        An example where this functionality is used is :py:class:`~pynwb.icephys.IntracellularRecordingsTable`
        where only one of stimulus or response data was recorded. In such cases, the timeseries object for the
        empty stimulus :py:class:`~pynwb.base.TimeSeriesReference` could be set to the response series, or vice versa.

        :returns: Returns :py:class:`~pynwb.base.TimeSeriesReference`
        """

        return cls(-1, -1, timeseries)


@register_class('TimeSeriesReferenceVectorData', CORE_NAMESPACE)
class TimeSeriesReferenceVectorData(VectorData):
    """
    Column storing references to a TimeSeries (rows). For each TimeSeries this VectorData
    column stores the start_index and count to indicate the range in time to be selected
    as well as an object reference to the TimeSeries.

    **Representing missing values** In practice we sometimes need to be able to represent missing values,
    e.g., in the :py:class:`~pynwb.icephys.IntracellularRecordingsTable` we have
    :py:class:`~pynwb.base.TimeSeriesReferenceVectorData` to link to stimulus and
    response recordings, but a user can specify either only one of them or both. Since there is no
    ``None`` value for a complex types like ``(idx_start, count, TimeSeries)``, NWB defines
    ``None`` as ``(-1, -1, TimeSeries)`` for storage, i.e., if the ``idx_start`` (and ``count``) is negative
    then this indicates an invalid link (in practice both ``idx_start`` and ``count`` must always
    either both be positive or both be negative). When selecting data via the
    :py:meth:`~pynwb.base.TimeSeriesReferenceVectorData.get` or
    :py:meth:`~object.__getitem__`
    functions, ``(-1, -1, TimeSeries)`` values are replaced by the corresponding
    :py:class:`~pynwb.base.TimeSeriesReferenceVectorData.TIME_SERIES_REFERENCE_NONE_TYPE` tuple
    to avoid exposing NWB storage internals to the user and simplifying the use of and checking
    for missing values. **NOTE:** We can still inspect the raw data values by looking at ``self.data``
    directly instead.

    :cvar TIME_SERIES_REFERENCE_TUPLE:
    :cvar TIME_SERIES_REFERENCE_NONE_TYPE:
    """

    TIME_SERIES_REFERENCE_TUPLE = TimeSeriesReference
    """Return type when calling :py:meth:`~pynwb.base.TimeSeriesReferenceVectorData.get` or
    :py:meth:`~object.__getitem__`"""

    TIME_SERIES_REFERENCE_NONE_TYPE = TIME_SERIES_REFERENCE_TUPLE(None, None, None)
    """Tuple used to represent None values when calling :py:meth:`~pynwb.base.TimeSeriesReferenceVectorData.get` or
    :py:meth:`~object.__getitem__`. See also
    :py:class:`~pynwb.base.TimeSeriesReferenceVectorData.TIME_SERIES_REFERENCE_TUPLE`"""

    @docval({'name': 'name', 'type': str, 'doc': 'the name of this VectorData', 'default': 'timeseries'},
            {'name': 'description', 'type': str, 'doc': 'a description for this column',
             'default': "Column storing references to a TimeSeries (rows). For each TimeSeries this "
                        "VectorData column stores the start_index and count to indicate the range in time "
                        "to be selected as well as an object reference to the TimeSeries."},
            *get_docval(VectorData.__init__, 'data'),
            allow_positional=AllowPositional.WARNING,)
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # CAUTION: Define any logic specific for init in the self._init_internal function, not here!
        self._init_internal()

    def _init_internal(self):
        """
        Called from __init__ to perform initialization specific to this class. This is done
        here due to the :py:class:`~pynwb.io.epoch.TimeIntervalsMap` having to migrate legacy VectorData
        to TimeSeriesReferenceVectorData. In this way, if dedicated logic init logic needs
        to be added to this class then we have a place for it without having to also
        update :py:class:`~pynwb.io.epoch.TimeIntervalsMap` (which would likely get forgotten)
        """
        pass

    @docval({'name': 'val', 'type': (TIME_SERIES_REFERENCE_TUPLE, tuple),
             'doc': 'the value to add to this column. If this is a regular tuple then it '
                    'must be convertible to a TimeSeriesReference'})
    def add_row(self, **kwargs):
        """Append a data value to this column."""
        val = kwargs['val']
        if not isinstance(val, self.TIME_SERIES_REFERENCE_TUPLE):
            val = self.TIME_SERIES_REFERENCE_TUPLE(*val)
        val.check_types()
        super().append(val)

    @docval({'name': 'arg', 'type': (TIME_SERIES_REFERENCE_TUPLE, tuple),
             'doc': 'the value to append to this column. If this is a regular tuple then it '
                    'must be convertible to a TimeSeriesReference'})
    def append(self, **kwargs):
        """Append a data value to this column."""
        arg = kwargs['arg']
        if not isinstance(arg, self.TIME_SERIES_REFERENCE_TUPLE):
            arg = self.TIME_SERIES_REFERENCE_TUPLE(*arg)
        arg.check_types()
        super().append(arg)

    def get(self, key, **kwargs):
        """
        Retrieve elements from this object.

        The function uses :py:class:`~pynwb.base.TimeSeriesReferenceVectorData.TIME_SERIES_REFERENCE_TUPLE`
        to describe individual records in the dataset. This allows the code to avoid exposing internal
        details of the schema to the user and simplifies handling of missing values by explicitly
        representing missing values via
        :py:class:`~pynwb.base.TimeSeriesReferenceVectorData.TIME_SERIES_REFERENCE_NONE_TYPE`
        rather than the internal representation used for storage of ``(-1, -1, TimeSeries)``.

        :param key: Selection of the elements
        :param kwargs: Ignored

        :returns: :py:class:`~pynwb.base.TimeSeriesReferenceVectorData.TIME_SERIES_REFERENCE_TUPLE` if a single
                  element is being selected. Otherwise return a list of
                  :py:class:`~pynwb.base.TimeSeriesReferenceVectorData.TIME_SERIES_REFERENCE_TUPLE` objects.
                  Missing values are represented by
                  :py:class:`~pynwb.base.TimeSeriesReferenceVectorData.TIME_SERIES_REFERENCE_NONE_TYPE`
                  in which all values (i.e., idx_start, count, timeseries) are set to None.
        """
        vals = super().get(key)
        # we only selected one row.
        if isinstance(key, (int, np.integer)):
            # NOTE: If we never wrote the data to disk, then vals will be a single tuple.
            #       If the data is loaded from an h5py.Dataset then vals will be a single
            #       np.void object. I.e., an alternative check would be
            #       if isinstance(vals, tuple) or isinstance(vals, np.void):
            #          ...
            if vals[0] < 0 or vals[1] < 0:
                return self.TIME_SERIES_REFERENCE_NONE_TYPE
            else:
                return self.TIME_SERIES_REFERENCE_TUPLE(*vals)
        else:  # key selected multiple rows
            # When loading from HDF5 we get an np.ndarray otherwise we get list-of-list. This
            # makes the values consistent and transforms the data to use our namedtuple type
            re = [self.TIME_SERIES_REFERENCE_NONE_TYPE
                  if (v[0] < 0 or v[1] < 0) else self.TIME_SERIES_REFERENCE_TUPLE(*v)
                  for v in vals]
            return re
