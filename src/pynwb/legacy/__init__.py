from hdmf.utils import docval, getargs
from .. import get_type_map as _pynwb_get_type_map, NWBContainer
from .map import ObjectMapperLegacy as ObjectMapper


__TYPE_MAP = None
_PENDING_MAPS = []


def get_type_map(**kwargs):
    """
    Get a TypeMap to use for I/O for Allen Institute Brain Observatory files (NWB v1.0.6)
    """
    global __TYPE_MAP
    if __TYPE_MAP is None:
        # Lazily copy the global TypeMap and register legacy ObjectMappers on first use
        # so importing pynwb does not incur a full TypeMap deepcopy.
        type_map = _pynwb_get_type_map()
        type_map.register_map(NWBContainer, ObjectMapper)
        for container_cls, mapper_cls in _PENDING_MAPS:
            type_map.register_map(container_cls, mapper_cls)
        __TYPE_MAP = type_map
    return __TYPE_MAP


# a function to register an object mapper for a container class
@docval({"name": "container_cls", "type": type,
         "doc": "the Container class for which the given ObjectMapper class gets used for"},
        {"name": "mapper_cls", "type": type, "doc": "the ObjectMapper class to use to map", 'default': None},
        is_method=False)
def register_map(**kwargs):
    """Register an ObjectMapper to use for a Container class type
    If mapper_cls is not specified, returns a decorator for registering an ObjectMapper class
    as the mapper for container_cls. If mapper_cls specified, register the class as the mapper for container_cls
    """

    container_cls, mapper_cls = getargs('container_cls', 'mapper_cls', kwargs)

    def _dec(cls):
        if __TYPE_MAP is None:
            _PENDING_MAPS.append((container_cls, cls))
        else:
            __TYPE_MAP.register_map(container_cls, cls)
        return cls
    if mapper_cls is None:
        return _dec
    else:
        _dec(mapper_cls)


from . import io  # noqa: F401,E402
