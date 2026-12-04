from dirdiff.engines.base import (
    DiffEngineProtocol,
    DiffEngineRow,
    DiffSide,
    DiffsitterEngineConfig,
    DiffSummary,
    DifftasticEngineConfig,
    DirdiffEngineConfig,
    DirdiffError,
    EngineConfig,
    EngineWarning,
    GitAlgorithm,
    GitColorMoved,
    GitColorMovedWs,
    GitEngineConfig,
    GitWordBoundaryMode,
    GumTreeEngineConfig,
    GumTreeMatcher,
    InlineToken,
    InlineTokenStatus,
    PairedMove,
    TokenDiffEngineConfig,
    UnpairedMove,
    git_executable,
)
from dirdiff.engines.diffsitter import DiffsitterDiffEngine
from dirdiff.engines.difftastic import DifftasticDiffEngine
from dirdiff.engines.git import GitDiffEngine
from dirdiff.engines.gumtree import GumTreeDiffEngine
from dirdiff.engines.textdiff import TextDiffEngine
from dirdiff.engines.tokendiff import TokenDiffEngine


# Lives in the facade rather than base.py: selection imports the concrete
# engine modules, which themselves depend on base.py.
def engine(config: EngineConfig) -> DiffEngineProtocol:
    match config:
        case GitEngineConfig(
            algorithm=algorithm,
            ignore_space_change=ignore_space_change,
            word_diff=word_diff,
            word_boundary=word_boundary,
            color_moved=color_moved,
            color_moved_ws=color_moved_ws,
        ):
            return GitDiffEngine(
                algorithm=algorithm,
                color_moved=color_moved,
                color_moved_ws=color_moved_ws,
                ignore_space_change=ignore_space_change,
                word_diff=word_diff,
                word_boundary=word_boundary,
            )
        case DifftasticEngineConfig(ignore_comments=ignore_comments):
            return DifftasticDiffEngine(ignore_comments=ignore_comments)
        case GumTreeEngineConfig(matcher=matcher):
            return GumTreeDiffEngine(matcher=matcher)
        case DiffsitterEngineConfig():
            return DiffsitterDiffEngine()
        case TokenDiffEngineConfig():
            return TokenDiffEngine()
        case DirdiffEngineConfig():
            return TextDiffEngine()


__all__ = [
    "DiffEngineProtocol",
    "DiffEngineRow",
    "DiffSide",
    "DiffSummary",
    "DirdiffError",
    "EngineConfig",
    "EngineWarning",
    "GitAlgorithm",
    "GitColorMoved",
    "GitColorMovedWs",
    "GitWordBoundaryMode",
    "GumTreeMatcher",
    "InlineToken",
    "InlineTokenStatus",
    "PairedMove",
    "UnpairedMove",
    "engine",
    "git_executable",
]
