from dirdiff.structural_engines.base import (
    SemStructureEngineConfig,
    Structure,
    StructureEngineConfig,
    StructureEngineProtocol,
    StructureUnavailable,
)
from dirdiff.structural_engines.sem import SemStructureEngine

__all__ = [
    "Structure",
    "StructureEngineConfig",
    "StructureUnavailable",
    "structure_engine",
]


# Lives in the facade rather than base.py: selection imports the concrete
# engine modules, which themselves depend on base.py.
def structure_engine(config: StructureEngineConfig) -> StructureEngineProtocol:
    match config:
        case SemStructureEngineConfig(hide_cosmetic=hide_cosmetic):
            return SemStructureEngine(hide_cosmetic=hide_cosmetic)
