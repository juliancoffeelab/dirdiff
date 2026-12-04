from collections.abc import Callable
from pathlib import Path

from dirdiff.structural_engines.base import (
    Analysis,
    Item,
    LineRange,
    Pair,
    Relation,
    SemStructureEngineConfig,
    Structure,
    StructureEngineConfig,
    StructureUnavailable,
)
from dirdiff.structural_engines.sem import sem_analyze
from dirdiff.structural_engines.status import derive_structure

__all__ = [
    "Analysis",
    "Item",
    "LineRange",
    "Pair",
    "Relation",
    "Structure",
    "StructureEngineConfig",
    "StructureUnavailable",
    "derive_structure",
    "sem_analyze",
    "structure_engine",
]


# Lives in the facade rather than base.py: selection imports the concrete
# engine modules, which themselves depend on base.py.
def structure_engine(
    config: StructureEngineConfig,
) -> Callable[[Path, Path], Analysis]:
    match config:
        case SemStructureEngineConfig(hide_cosmetic=hide_cosmetic):
            return lambda old, new: sem_analyze(
                old, new, hide_cosmetic=hide_cosmetic
            )
