"""One data module per fixture repository; ALL_SPECS is the generation order."""

from .envstack import SPEC as ENVSTACK
from .fieldlog import SPEC as FIELDLOG
from .flatparse import SPEC as FLATPARSE
from .relnotes import SPEC as RELNOTES
from .reqeusts_toolbelt import SPEC as REQEUSTS_TOOLBELT
from .swiftrsa import SPEC as SWIFTRSA
from .textstamp import SPEC as TEXTSTAMP

# Generation / display order.
ALL_SPECS = (
    TEXTSTAMP,
    FLATPARSE,
    REQEUSTS_TOOLBELT,
    FIELDLOG,
    SWIFTRSA,
    RELNOTES,
    ENVSTACK,
)
