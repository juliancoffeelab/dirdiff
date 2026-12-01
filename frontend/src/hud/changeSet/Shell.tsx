import {
  Show,
  batch,
  createMemo,
  createSignal,
  onCleanup,
  onMount,
  type Accessor,
  type JSX,
} from "solid-js";
import { createStore, type SetStoreFunction } from "solid-js/store";
import { useToasts } from "../../comp/Toasts";
import { assert, expect } from "../../utils";
import {
  fileCardIndex,
  fileCardsIn,
  markSelectionSide,
  renderDamaged,
  type HunkPosition,
} from "../fileCard/FileCard";
import {
  NavigationProvider,
  hunkParticipates,
  hunkTargetsOf,
  readHunkIdentity,
  readHunkSet,
  storedHunkTarget,
  useNavigation,
} from "../navigation";
import { useHudView } from "../view";

type GlobalSelectedHunk = {
  position: HunkPosition;
  hasMore: boolean;
};

// Separate readers, because Solid marks everything downstream of a written
// signal even when a memo in between yields the same value: each File's
// position and the selected File must not hang off the global position, which
// changes on every selection and every File's load.
export type HunkDisplay = {
  selectedFileIndex: Accessor<number | null>;
  // Null until the first calculation.
  fileSelectedHunk(fileIndex: number): HunkPosition | null;
};

type ChangeSetShellProps = {
  helpOpen: boolean;
  debugOpen: boolean;
  historyOpen: boolean;
  onToggleTree: () => void;
  onToggleView: () => void;
  onToggleHistory: () => void;
  onReload: () => void;
  onToggleHelp: () => void;
  onHelpOpenChange: (open: boolean) => void;
  onToggleDebug: () => void;
  onToggleOptions: () => void;
  children: (hunkDisplay: HunkDisplay) => JSX.Element;
};

export function ChangeSetShell(props: ChangeSetShellProps): JSX.Element {
  let root!: HTMLElement;
  const [selectedFileIndex, setSelectedFileIndex] = createSignal<number | null>(
    null,
  );
  const [globalSelectedHunk, setGlobalSelectedHunk] =
    createSignal<GlobalSelectedHunk | null>(null);
  // Indexed by manifest File: a FileCard reads only its own entry.
  const [filePositions, setFilePositions] = createStore<HunkPosition[]>([]);

  // Native document listener: a drag may start anywhere in the ChangeSet and
  // CSS
  // needs the side marker before selection leaves the initial cell. Removed on
  // cleanup so inactive Tabs stop changing grid attributes.
  onMount(() => {
    function selectDiffSide(event: PointerEvent): void {
      markSelectionSide(root, event.target);
    }

    document.addEventListener("pointerdown", selectDiffSide);
    onCleanup(() => {
      document.removeEventListener("pointerdown", selectDiffSide);
    });
  });

  return (
    <section
      ref={root}
      class="change-set-root"
      data-change-set-root
      // The review view covers this section without removing its layout, so
      // its controls would still take focus, and focus scrolls the locked
      // document.
      inert={props.historyOpen}
    >
      <NavigationProvider root={() => root}>
        <Hotkeys
          historyOpen={props.historyOpen}
          onToggleTree={props.onToggleTree}
          onToggleView={props.onToggleView}
          onToggleHistory={props.onToggleHistory}
          onReload={props.onReload}
          onToggleHelp={props.onToggleHelp}
          onToggleDebug={props.onToggleDebug}
          onToggleOptions={props.onToggleOptions}
        />
        {props.children({
          selectedFileIndex,
          fileSelectedHunk: (fileIndex) => filePositions[fileIndex] ?? null,
        })}
        <HunkDisplayObserver
          root={() => root}
          setFilePositions={setFilePositions}
          onDisplayChange={(display) => {
            setSelectedFileIndex(display.selectedFileIndex);
            setGlobalSelectedHunk(display.globalSelectedHunk);
          }}
        />
        <div class="hud-stack">
          <Show when={props.debugOpen}>
            <DebugHud globalSelectedHunk={globalSelectedHunk} />
          </Show>
          <HintHud
            helpOpen={props.helpOpen}
            onToggleHelp={props.onToggleHelp}
          />
        </div>
        <HelpModal
          open={props.helpOpen}
          onOpenChange={props.onHelpOpenChange}
        />
      </NavigationProvider>
    </section>
  );
}

type HotkeysProps = {
  historyOpen: boolean;
  onToggleTree: () => void;
  onToggleView: () => void;
  onToggleHistory: () => void;
  onReload: () => void;
  onToggleHelp: () => void;
  onToggleDebug: () => void;
  onToggleOptions: () => void;
};

function Hotkeys(props: HotkeysProps): null {
  const navigation = useNavigation();
  const toast = useToasts();
  // Focus may sit anywhere in the ChangeSet, so this is a document listener.
  // It must be removed before another active shell installs its own.
  onMount(() => {
    function onKeyDown(event: KeyboardEvent): void {
      if (event.defaultPrevented) {
        return;
      }
      if (event.metaKey || event.ctrlKey) {
        return;
      }
      if (event.altKey) {
        return;
      }
      const target = event.target;
      if (target instanceof HTMLElement) {
        if (target.isContentEditable) {
          return;
        }
        if (
          target instanceof HTMLInputElement ||
          target instanceof HTMLTextAreaElement
        ) {
          return;
        }
        if (target instanceof HTMLSelectElement) {
          return;
        }
      }

      // The review view covers the code, the file tree and the developer
      // metrics, so these keys would change things the reader cannot see.
      if (
        props.historyOpen &&
        (event.code === "KeyN" ||
          event.code === "KeyP" ||
          event.code === "KeyT" ||
          event.code === "KeyD")
      ) {
        return;
      }
      if (event.code === "KeyN" && event.shiftKey) {
        event.preventDefault();
        void navigation
          .navigate({ kind: "previous-hunk" })
          .catch((error: unknown) =>
            toast.showError("Navigation failed", error),
          );
        return;
      }
      if (event.code === "KeyN") {
        event.preventDefault();
        void navigation
          .navigate({ kind: "next-hunk" })
          .catch((error: unknown) =>
            toast.showError("Navigation failed", error),
          );
        return;
      }
      if (event.code === "KeyP") {
        event.preventDefault();
        void navigation
          .navigate({ kind: "top" })
          .catch((error: unknown) =>
            toast.showError("Navigation failed", error),
          );
        return;
      }
      if (event.code === "KeyT") {
        event.preventDefault();
        props.onToggleTree();
        return;
      }
      if (event.code === "KeyI") {
        event.preventDefault();
        props.onToggleView();
        return;
      }
      if (event.code === "KeyM") {
        event.preventDefault();
        props.onToggleHistory();
        return;
      }
      if (event.code === "KeyR") {
        event.preventDefault();
        props.onReload();
        return;
      }
      if (event.code === "KeyD") {
        event.preventDefault();
        props.onToggleDebug();
        return;
      }
      if (event.code === "KeyH") {
        event.preventDefault();
        props.onToggleHelp();
        return;
      }
      if (event.code === "KeyO") {
        event.preventDefault();
        props.onToggleOptions();
      }
    }

    document.addEventListener("keydown", onKeyDown);
    onCleanup(() => document.removeEventListener("keydown", onKeyDown));
  });

  return null;
}

type DebugMetrics = {
  fps: string;
  nodes: string;
  spans: string;
};

type DebugHudProps = {
  globalSelectedHunk: Accessor<GlobalSelectedHunk | null>;
};

type HintHudProps = {
  helpOpen: boolean;
  onToggleHelp: () => void;
};

function HintHud(props: HintHudProps): JSX.Element {
  const navigation = useNavigation();
  const view = useHudView();
  const toast = useToasts();
  return (
    <nav class="hint-hud" aria-label="Hunk navigation">
      <button
        type="button"
        onClick={() =>
          void navigation
            .navigate({ kind: "next-hunk" })
            .catch((error: unknown) =>
              toast.showError("Navigation failed", error),
            )
        }
        title="Next hunk (n)"
        disabled={view() === "structure"}
      >
        Next <kbd>n</kbd>
      </button>
      <button
        type="button"
        onClick={() =>
          void navigation
            .navigate({ kind: "previous-hunk" })
            .catch((error: unknown) =>
              toast.showError("Navigation failed", error),
            )
        }
        title="Previous hunk (N)"
        disabled={view() === "structure"}
      >
        Prev <kbd>N</kbd>
      </button>
      <button
        type="button"
        aria-expanded={props.helpOpen}
        onClick={props.onToggleHelp}
        title="Hotkey help (h)"
      >
        Help <kbd>h</kbd>
      </button>
    </nav>
  );
}

function DebugHud(props: DebugHudProps): JSX.Element {
  const [metrics, setMetrics] = createSignal<DebugMetrics>({
    fps: "--",
    nodes: "--",
    spans: "--",
  });
  const hunkMetric = createMemo(() => {
    const hunk = props.globalSelectedHunk();
    if (hunk === null) {
      return "--/--";
    }
    return `${hunk.position.current ?? "—"}/${hunk.position.total}${
      hunk.hasMore ? "+" : ""
    }`;
  });
  let frame = 0;
  let sampleStartedAt = performance.now();
  let sampleFrames = 0;
  let displayUpdatedAt = sampleStartedAt;
  let currentFps = 0;

  let nodesCountedAt = sampleStartedAt;
  let countTimer: number | null = null;

  // FPS needs an animation-frame loop. The full-document counts are slow, so
  // they run at most every five seconds in their own macrotask; during a
  // sustained scroll they go stale rather than steal time from the FPS sample.
  onMount(() => {
    function updateFps(): void {
      setMetrics((current) => ({
        ...current,
        fps: currentFps ? String(Math.round(currentFps)) : "--",
      }));
    }

    function scheduleNodeCount(): void {
      if (countTimer !== null) {
        return;
      }
      countTimer = window.setTimeout(() => {
        countTimer = null;
        setMetrics((current) => ({
          ...current,
          nodes: document.querySelectorAll("*").length.toLocaleString(),
          spans: document.querySelectorAll("span").length.toLocaleString(),
        }));
      }, 0);
    }

    function tick(now: number): void {
      sampleFrames += 1;
      const sampleElapsed = now - sampleStartedAt;
      if (sampleElapsed >= 400) {
        currentFps = (sampleFrames * 1000) / sampleElapsed;
        sampleStartedAt = now;
        sampleFrames = 0;
      }
      if (now - displayUpdatedAt >= 900) {
        updateFps();
        displayUpdatedAt = now;
      }
      if (now - nodesCountedAt >= 5000) {
        nodesCountedAt = now;
        scheduleNodeCount();
      }
      frame = requestAnimationFrame(tick);
    }

    updateFps();
    scheduleNodeCount();
    frame = requestAnimationFrame(tick);
    onCleanup(() => {
      cancelAnimationFrame(frame);
      if (countTimer !== null) {
        window.clearTimeout(countTimer);
      }
    });
  });

  return (
    <div class="debug-hud" aria-label="Developer metrics">
      <DebugMetric label="FPS" value={metrics().fps} />
      <div class="debug-hud-counts">
        <DebugMetric label="Nodes" value={metrics().nodes} />
        <DebugMetric label="Spans" value={metrics().spans} />
        <DebugMetric label="Hunks" value={hunkMetric()} />
      </div>
    </div>
  );
}

function DebugMetric(props: { label: string; value: string }): JSX.Element {
  return (
    <div class="debug-metric">
      <span class="debug-metric-label">{props.label}</span>
      <strong class="debug-metric-value">{props.value}</strong>
    </div>
  );
}

type CalculatedHunkDisplay = {
  selectedFileIndex: number | null;
  globalSelectedHunk: GlobalSelectedHunk;
};

type HunkDisplayObserverProps = {
  root: Accessor<HTMLElement>;
  setFilePositions: SetStoreFunction<HunkPosition[]>;
  onDisplayChange: (display: CalculatedHunkDisplay) => void;
};

function HunkDisplayObserver(props: HunkDisplayObserverProps): null {
  const toast = useToasts();
  onMount(() => {
    const root = props.root();

    // The DOM stays the authority; these mirror it per FileCard, indexed by
    // manifest File, so a mutated card is re-read alone. `stable` counts every
    // target, skipped ones included; `more` says that loading or expansion can
    // still add targets.
    type CardFacts = {
      stable: number;
      participating: number;
      more: boolean;
    };
    let cards: HTMLElement[] = [];
    let facts: CardFacts[] = [];
    let selectedCard: HTMLElement | null = null;
    // The selected card's 1-based target position, reused while neither that
    // card's targets nor its selection changed.
    let selectedLocalCurrent: number | null = null;
    // Cards whose targets may have changed, and cards that gained or lost the
    // selection, since the last calculation.
    const changedCards = new Set<HTMLElement>();
    const reselectedCards = new Set<HTMLElement>();

    function readFacts(card: HTMLElement, fileIndex: number): CardFacts {
      const hunkSet = readHunkSet(card);
      const targets = hunkTargetsOf(card);
      for (const target of targets) {
        assert(
          readHunkIdentity(target).fileIndex === fileIndex,
          `FileCard ${fileIndex} contains a hunk with invalid coordinates.`,
        );
      }
      return {
        stable: targets.length,
        participating: targets.filter(hunkParticipates).length,
        more:
          hunkSet.kind === "husk" || hunkSet.kind === "lazy" || hunkSet.skipped,
      };
    }

    // Scroll-follow changes selection on every eligible scroll, so a
    // selection-only calculation re-reads no card's targets but the selected
    // one's. `reindex` reads every card: the first calculation, and a
    // replacement snapshot's new cards.
    function calculateDisplay(reindex: boolean): CalculatedHunkDisplay {
      if (reindex) {
        cards = fileCardsIn(root);
        facts = cards.map((card, fileIndex) => {
          assert(
            fileCardIndex(card) === fileIndex,
            "FileCards must keep manifest order.",
          );
          return readFacts(card, fileIndex);
        });
      } else {
        for (const card of changedCards) {
          const fileIndex = fileCardIndex(card);
          facts[fileIndex] = readFacts(card, fileIndex);
        }
      }

      const previousCard = reindex ? null : selectedCard;
      const selected = (
        reindex
          ? cards
          : [
              ...new Set([
                ...reselectedCards,
                ...(previousCard === null ? [] : [previousCard]),
              ]),
            ]
      ).filter((card) => card.dataset.selectedHunkIndex !== undefined);
      if (cards.length === 0) {
        assert(
          selected.length === 0,
          "Empty ChangeSet contains a selected FileCard.",
        );
      } else {
        assert(
          selected.length === 1,
          "A non-empty ChangeSet requires exactly one selected FileCard.",
        );
      }
      selectedCard = selected[0] ?? null;

      let selectedFileIndex: number | null = null;
      if (selectedCard === null) {
        selectedLocalCurrent = null;
      } else {
        selectedFileIndex = fileCardIndex(selectedCard);
        if (
          selectedCard !== previousCard ||
          changedCards.has(selectedCard) ||
          reselectedCards.has(selectedCard)
        ) {
          const targets = hunkTargetsOf(selectedCard);
          selectedLocalCurrent =
            targets.indexOf(storedHunkTarget(selectedCard, targets)) + 1;
        }
      }
      const localCurrent = selectedLocalCurrent;
      let stablePositionOffset = 0;
      let participatingTotal = 0;
      let hasMore = false;
      facts.forEach((cardFacts, fileIndex) => {
        if (selectedFileIndex !== null && fileIndex < selectedFileIndex) {
          stablePositionOffset += cardFacts.stable;
        }
        participatingTotal += cardFacts.participating;
        hasMore ||= cardFacts.more;
      });

      const position = (fileIndex: number): HunkPosition => ({
        current: fileIndex === selectedFileIndex ? localCurrent : null,
        total: expect(facts[fileIndex], "Every FileCard has hunk facts.")
          .participating,
      });
      if (reindex) {
        props.setFilePositions(
          facts.map((_, fileIndex) => position(fileIndex)),
        );
      } else {
        for (const card of new Set([
          ...changedCards,
          ...(previousCard === null ? [] : [previousCard]),
          ...(selectedCard === null ? [] : [selectedCard]),
        ])) {
          const fileIndex = fileCardIndex(card);
          props.setFilePositions(fileIndex, position(fileIndex));
        }
      }
      return {
        selectedFileIndex,
        globalSelectedHunk: {
          position: {
            current:
              localCurrent === null
                ? null
                : stablePositionOffset + localCurrent,
            total: participatingTotal,
          },
          hasMore,
        },
      };
    }

    let alive = true;
    let observer: MutationObserver | null = null;
    let queued = false;
    onCleanup(() => {
      alive = false;
      observer?.disconnect();
    });

    // TextDiffGrid places its row targets during mount, after FileCard updates
    // `data-hunk-set`; the microtask waits for that to finish.
    function queueDisplayCalculation(): void {
      if (queued) {
        return;
      }
      queued = true;
      queueMicrotask(() => {
        queued = false;
        if (!alive) {
          return;
        }
        try {
          const mutated = [...changedCards, ...reselectedCards];
          // A replacement snapshot mounts new cards in place of the indexed
          // ones.
          const reindex =
            cards.length === 0 ||
            mutated.some(
              (card) =>
                !card.isConnected || cards[fileCardIndex(card)] !== card,
            );
          if (
            reindex
              ? renderDamaged(root)
              : mutated.some((card) =>
                  card.hasAttribute("data-file-render-error"),
                )
          ) {
            // The renderer already exposed terminal local damage and its
            // Toast. Preserve the last successful display without repair or
            // duplication.
            observer?.disconnect();
            return;
          }
          // Readers see one calculation whole: a header's position, the FileTree
          // highlight and DebugHud never disagree about the selected File.
          batch(() => props.onDisplayChange(calculateDisplay(reindex)));
        } catch (error) {
          observer?.disconnect();
          toast.showError(
            "Could not calculate hunk display",
            error instanceof Error
              ? error
              : new Error("Hunk display calculation threw a non-Error value."),
          );
        }
        changedCards.clear();
        reselectedCards.clear();
      });
    }

    // The snapshot writes its initial selection synchronously during its mount,
    // so attach in a microtask, after FileCards and their rows have mounted.
    // `alive` guards queued microtasks against reading detached DOM.
    queueMicrotask(() => {
      if (!alive || !root.isConnected) {
        return;
      }
      observer = new MutationObserver((records) => {
        for (const record of records) {
          assert(
            record.target instanceof HTMLElement,
            "Hunk display attributes belong to FileCards.",
          );
          (record.attributeName === "data-selected-hunk-index"
            ? reselectedCards
            : changedCards
          ).add(record.target);
        }
        queueDisplayCalculation();
      });
      // data-selected-hunk-kind and data-selected-hunk-bay are deliberately
      // not watched: selectHunk() writes the index attribute on every
      // selection, so the index mutation already wakes the observer, and the
      // callback reads the whole identity from the live dataset.
      observer.observe(root, {
        subtree: true,
        attributes: true,
        attributeFilter: [
          "data-hunk-set",
          "data-selected-hunk-index",
          "data-file-render-error",
        ],
      });
      queueDisplayCalculation();
    });
  });
  return null;
}

function HelpModal(props: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}): JSX.Element {
  return (
    <Show when={props.open}>
      <div
        class="help-modal-backdrop"
        onClick={() => props.onOpenChange(false)}
      >
        <section
          class="help-modal"
          aria-label="Hotkey help"
          onClick={(event) => event.stopPropagation()}
        >
          <div class="help-modal-header">
            <strong>Hotkeys</strong>
            <button type="button" onClick={() => props.onOpenChange(false)}>
              Close
            </button>
          </div>
          <HotkeyHelpSection title="Navigation">
            <HotkeyHelpRow keys="n" label="Go to the next hunk" />
            <HotkeyHelpRow keys="N" label="Go to the previous hunk" />
            <HotkeyHelpRow keys="p" label="Go to the top" />
          </HotkeyHelpSection>
          <HotkeyHelpSection title="UI">
            <HotkeyHelpRow keys="t" label="Toggle the file tree" />
            <HotkeyHelpRow keys="i" label="Toggle inline diff view" />
            <HotkeyHelpRow keys="m" label="Toggle review History" />
            <HotkeyHelpRow keys="o" label="Toggle engine options" />
          </HotkeyHelpSection>
          <HotkeyHelpSection title="Misc">
            <HotkeyHelpRow keys="r" label="Reload the current diff" />
            <HotkeyHelpRow keys="d" label="Toggle developer metrics" />
            <HotkeyHelpRow keys="h" label="Toggle this help panel" />
          </HotkeyHelpSection>
        </section>
      </div>
    </Show>
  );
}

function HotkeyHelpSection(props: {
  title: string;
  children: JSX.Element;
}): JSX.Element {
  return (
    <section class="help-modal-section">
      <h2>{props.title}</h2>
      <div class="help-modal-grid">{props.children}</div>
    </section>
  );
}

function HotkeyHelpRow(props: { keys: string; label: string }): JSX.Element {
  return (
    <div class="help-hud-row">
      <kbd>{props.keys}</kbd>
      <span>{props.label}</span>
    </div>
  );
}
