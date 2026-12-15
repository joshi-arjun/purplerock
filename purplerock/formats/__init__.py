from typing import Dict, Type

from purplerock.core.format_base import VideoFormat
from purplerock.formats.n_level import NLevelExplainerFormat

FORMAT_REGISTRY: Dict[str, Type[VideoFormat]] = {
    NLevelExplainerFormat.name: NLevelExplainerFormat,
}


def get_format(name: str) -> VideoFormat:
    if name not in FORMAT_REGISTRY:
        available = ", ".join(FORMAT_REGISTRY.keys())
        raise ValueError(f"Unknown format '{name}'. Available: {available}")
    return FORMAT_REGISTRY[name]()