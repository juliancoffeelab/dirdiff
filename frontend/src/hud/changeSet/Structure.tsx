/**
 * The graph is laid out again only by an explicit action (a block opened or
 * collapsed, Collapse all / Open all, Retry); hover and the
 * pointer outline never move a box. The structure record stays in its
 * TanStack query and is never copied into another store.
 */
import {
  For,
  Show,
  createMemo,
  createSelector,
  createSignal,
  createUniqueId,
  on,
  onCleanup,
  onMount,
  type JSX,
} from "solid-js";
import {
  createMutation,
  createQuery,
  useQueryClient,
} from "@tanstack/solid-query";
import elkWorkerUrl from "elkjs/lib/elk-worker.min.js?url";
import {
  api,
  type DiffParams,
  type EngineConfig,
  FLATFILE_BAY_KEY,
  type ManifestFile,
  type StructureBox,
  type StructureItem,
  type StructureItemSide,
} from "../../api/api";
import { Checkbox } from "../../comp/Checkbox";
import { OptionsPopover, placeUnder } from "../../comp/OptionsPopover";
import { Select } from "../../comp/Select";
import { ErrorPanel, RetryButton, useToasts } from "../../comp/Toasts";
import { assert, expect } from "../../utils";
import { TextDiffGrid, type TextGrid } from "../fileCard/FileCard";
import { linePins, type LinePins } from "../linePins";
import { useReview } from "../review/Review";
import type { StoredProfile } from "../Profile";
import {
  KIND_ICONS,
  blockLead,
  boxSide,
  boxStatusText,
  buildBlockTree,
  canOpen,
  cornerOf,
  countParts,
  fileStatus,
  shownOf,
  type BlockNode,
  type GraphBox,
  type KindIcon,
  type Lead,
  type Link,
  type SideFileIndexes,
  type Structure,
} from "./structureBlocks";
import {
  BOX_HEIGHT,
  HEADER_HEIGHT,
  blocksAt,
  lineWidth,
  nameInset,
  place,
  type Arrow,
  type PlacedGraph,
} from "./structureLayout";

/** A clicked item box; it keeps its item so a relayout cannot orphan it. */
type ItemSelection = {
  kind: "item";
  id: string;
  item: StructureItem;
  box: StructureBox;
};

/** A clicked arrow, with the links it stood for when it was clicked. */
type ArrowSelection = {
  kind: "arrow";
  key: string;
  from: string;
  to: string;
  status: Link["status"];
  links: Link[];
};

/**
 * A clicked in or out strip of a box, with the links of the arrows
 * reaching or leaving the box when it was clicked.
 */
type SideSelection = {
  kind: "side";
  id: string;
  side: "in" | "out";
  name: string;
  links: Link[];
};

// How much of the graph, in screen pixels per axis, a drag or wheel pan
// keeps inside the canvas.
const PAN_KEEP = 80;
// How far, in screen pixels, a press on the canvas moves before it pans.
const DRAG_START = 4;
const STRIP_WIDTH = 6;
// The kind icons, drawn in a 16 by 16 box with round strokes.
const ICON_PATHS: Record<KindIcon, string> = {
  function:
    "M10.5 2.5c-2 0-2.6 1.2-2.9 3L6.4 12c-.3 1.4-.8 1.8-1.9 1.6M4.5 6.5h6",
  type: "M4.5 2.5h7a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-7a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2ZM5.5 6h5M8 6v5",
  heading: "M5 3v10M11 3v10M5 8h6",
  variable: "M8 2.5 13.5 8 8 13.5 2.5 8Z",
  code: "M6 3c-1.5 0-2 .6-2 2v1.5c0 .8-.5 1.5-1.5 1.5C3.5 8 4 8.7 4 9.5V11c0 1.4.5 2 2 2M10 3c1.5 0 2 .6 2 2v1.5c0 .8.5 1.5 1.5 1.5-1 0-1.5.7-1.5 1.5V11c0 1.4-.5 2-2 2",
  file: "M4 2.5h5l3 3v8H4ZM9 2.5v3h3",
  directory: "M2.5 4.5h4l1.5 1.5h5.5v6.5h-11Z",
};
const GLIDE_MS = 180;
// How far inside the canvas edge an opened block larger than the canvas puts
// its top or left edge.
const OPEN_MARGIN = 16;
type ToggleAnchor =
  | { kind: "opened"; id: string }
  | { kind: "collapsed"; id: string; x: number; y: number };

// How many boxes the first layout opens blocks up to.
const START_BUDGET = 10;

// How many placed graphs stay kept. A fully open graph of about 9,000 SVG
// elements weighs about 1 MB, so the kept ones stay within tens of MB.
const KEPT_LAYOUTS = 32;

// The header's engine choice; sem is the one structure engine, so there is
// nothing to change it to.
const STRUCTURE_ENGINE = "sem";

/**
 * `engine` is the line-based engine whose File diff the item diff cuts.
 * `onOtherSnapshot` replaces the mounted Snapshot when the structure request
 * captured a different one.
 */
export function StructureView(props: {
  params: DiffParams;
  snapshotId: string;
  onOtherSnapshot: () => void;
  engine: EngineConfig;
  files: readonly ManifestFile[];
  fileIndexes: SideFileIndexes;
  profile: StoredProfile | null;
}): JSX.Element {
  // The review boundary mounted this view only after preferences loaded.
  const preferences = createQuery(() =>
    api.profile.preferences(props.profile?.id ?? null),
  );
  const structure = createQuery(() =>
    api.changeSet.structure(
      {
        engine: STRUCTURE_ENGINE,
        hide_cosmetic: expect(
          preferences.data,
          "The structure request requires loaded preferences.",
        ).sem_hide_cosmetic,
      },
      props.params,
      props.snapshotId,
      props.onOtherSnapshot,
    ),
  );
  // An answer about another Snapshot is never drawn over this one's diff.
  const record = () => {
    const answer = structure.data;
    return answer?.snapshot_id === props.snapshotId ? answer.record : undefined;
  };
  // One reader for every item diff this view mounts, like the lane's.
  const pins = linePins();
  return (
    <section class="structure-view" aria-label="Structure">
      <Show
        when={
          structure.isPending || (structure.isSuccess && record() === undefined)
        }
      >
        <p class="status">Loading structure...</p>
      </Show>
      <Show when={structure.error} keyed>
        {(error) => (
          <ErrorPanel title="Failed to load structure" error={error}>
            <RetryButton onRetry={() => void structure.refetch()} />
          </ErrorPanel>
        )}
      </Show>
      <Show when={record()} keyed>
        {(record) => (
          <StructureGraph
            structure={record}
            snapshotId={props.snapshotId}
            engine={props.engine}
            files={props.files}
            fileIndexes={props.fileIndexes}
            profile={props.profile}
            linePins={pins}
          />
        )}
      </Show>
    </section>
  );
}

function StructureGraph(props: {
  structure: Structure;
  snapshotId: string;
  engine: EngineConfig;
  files: readonly ManifestFile[];
  fileIndexes: SideFileIndexes;
  profile: StoredProfile | null;
  linePins: LinePins;
}): JSX.Element {
  const markerPrefix = createUniqueId();
  const legendId = createUniqueId();
  const toast = useToasts();
  const queryClient = useQueryClient();
  // The review boundary mounted this view only after preferences loaded.
  const preferences = createQuery(() =>
    api.profile.preferences(props.profile?.id ?? null),
  );
  const savePreferences = createMutation(() =>
    api.profile.savePreferences(queryClient),
  );
  // The ids of open blocks. An id the current tree lacks, or a block that
  // holds nothing, is simply not open.
  const [open, setOpen] = createSignal<ReadonlySet<string>>(new Set());
  const [hovered, setHovered] = createSignal<string | null>(null);
  // Outer first.
  const [pointerBlocks, setPointerBlocks] = createSignal<string[]>([]);
  const [selected, setSelected] = createSignal<
    ItemSelection | ArrowSelection | SideSelection | null
  >(null);
  const [placed, setPlaced] = createSignal<PlacedGraph | null>(null);
  const [layoutError, setLayoutError] = createSignal<unknown>(null);
  // The layout keeps its own units; only the drawn graph applies the zoom.
  const [zoom, setZoom] = createSignal(1);
  // In screen pixels.
  const [offset, setOffset] = createSignal({ x: 0, y: 0 });
  // The animation frame of the pan that centres a selection, 0 when none.
  // Every other offset change stops it first, so it never fights a pan, a
  // zoom or an anchoring; a press stops the graph where it is.
  let glide = 0;
  function stopGlide(): void {
    cancelAnimationFrame(glide);
    glide = 0;
  }
  onCleanup(stopGlide);
  function glideBy(dx: number, dy: number): void {
    stopGlide();
    const from = offset();
    let start: number | null = null;
    const step = (now: number): void => {
      start ??= now;
      const progress = Math.min(1, (now - start) / GLIDE_MS);
      const eased = 1 - (1 - progress) ** 3;
      setOffset({ x: from.x + dx * eased, y: from.y + dy * eased });
      glide = progress < 1 ? requestAnimationFrame(step) : 0;
    };
    glide = requestAnimationFrame(step);
  }
  let graphCanvas!: HTMLDivElement;
  let graphHeader!: HTMLElement;
  // The closed History toggle sits just under this header, as it sits under
  // a File header in Split: History places it under its first mounted one.
  const review = useReview();
  onMount(() => {
    review.setFileHeaderMounted(graphHeader, true);
    onCleanup(() => review.setFileHeaderMounted(graphHeader, false));
  });
  let legend!: HTMLDivElement;
  let legendTrigger!: HTMLButtonElement;

  function fitScale(layout: PlacedGraph): number {
    return Math.min(
      1,
      graphCanvas.clientWidth / layout.width,
      graphCanvas.clientHeight / layout.height,
    );
  }

  function zoomTo(scale: number, layout: PlacedGraph): number {
    const least = Math.min(fitScale(layout), 0.25);
    const next = Math.min(3, Math.max(least, scale));
    stopGlide();
    setZoom(next);
    return next;
  }

  // A graph already further out than PAN_KEEP allows (anchoring sets the
  // offset unlimited) may move back in, never further away.
  function panBy(dx: number, dy: number, layout: PlacedGraph): void {
    const axis = (at: number, by: number, size: number, room: number) => {
      const keep = Math.min(PAN_KEEP, size);
      return Math.min(
        Math.max(at + by, Math.min(at, keep - size)),
        Math.max(at, room - keep),
      );
    };
    const current = offset();
    setOffset({
      x: axis(current.x, dx, layout.width * zoom(), graphCanvas.clientWidth),
      y: axis(current.y, dy, layout.height * zoom(), graphCanvas.clientHeight),
    });
  }

  // A press on the canvas pans once it has moved DRAG_START pixels; the
  // click that ends a pan is swallowed, so it neither selects nor toggles.
  let press: {
    pointer: number;
    x: number;
    y: number;
    panning: boolean;
  } | null = null;
  let swallowClick = false;
  // While the newest layout runs, the drawn boxes are about to be replaced,
  // so a click on the graph selects or toggles nothing.
  let layingOut = false;

  const relationKinds = [
    ...new Set(props.structure.relations.map((relation) => relation.kind)),
  ].sort();

  function arrowHead(kind: string): "filled" | "hollow" | "open" {
    if (kind === "calls") {
      return "filled";
    }
    return kind === "typeref" ? "hollow" : "open";
  }

  function marker(status: Link["status"] | "unchanged", kind: string): string {
    return `url(#${markerPrefix}-${status}-${arrowHead(kind)})`;
  }

  // Opening, hover and selection never change the tree.
  const tree = createMemo(() =>
    buildBlockTree(props.structure, props.fileIndexes),
  );

  // Placed graphs by the open blocks they were placed for: a block opened and
  // collapsed again lands its earlier layout without waiting for ELK. Beyond
  // `KEPT_LAYOUTS`, the least recently used is dropped.
  const placings = createMemo(
    on([tree, () => props.files], () => new Map<string, PlacedGraph>()),
  );

  // Breadth-first from the top, the block hiding the most relations first,
  // while the visible boxes stay within `limit`. A finite limit never opens a
  // block that hides no relations; `Infinity` opens every block.
  function startOpen(limit: number): ReadonlySet<string> {
    const opened = new Set<string>();
    const { root } = tree();
    let visible = root.children.length;
    const openable = (node: BlockNode) =>
      canOpen(node) && (limit === Infinity || node.inside > 0);
    const queue = root.children.filter(openable);
    while (queue.length > 0) {
      queue.sort(
        (left, right) =>
          left.chain.length - right.chain.length || right.inside - left.inside,
      );
      const node = expect(queue.shift());
      // Opening trades the block's box for its children's boxes; a free
      // code child becomes a corner box, which is not counted, like a
      // parent code box.
      const added = node.children.length - (node.freeCode === null ? 1 : 2);
      if (visible + added > limit) {
        continue;
      }
      opened.add(node.id);
      visible += added;
      queue.push(...node.children.filter(openable));
    }
    return opened;
  }

  // Layout and anchoring are one step. The pointer outline is set at once, as
  // a pointer move would set it. A newer call supersedes an older one still
  // running.
  let layoutRun = 0;
  onCleanup(() => {
    layoutRun += 1;
  });
  // One ELK worker for the mounted view, so a layout never blocks the page.
  // elk-api settles a layout only on a message from the worker, so a worker
  // that fails to load or dies fails the layout here instead. Only Retry
  // after such a failure starts another worker.
  const elkApi = import("elkjs/lib/elk-api.js");
  function startWorker() {
    const worker = new Worker(elkWorkerUrl);
    const started = {
      worker,
      dead: false,
      failed: new Promise<never>((_, reject) => {
        worker.addEventListener("error", (event) => {
          started.dead = true;
          // The failed layout reports this error; left unhandled, the browser
          // reports it a second time as an uncaught page error.
          event.preventDefault();
          reject(
            new Error(`The ELK worker failed: ${event.message}`, {
              cause: event,
            }),
          );
        });
      }),
      elk: elkApi.then(
        ({ default: ELK }) => new ELK({ workerFactory: () => worker }),
      ),
    };
    return started;
  }
  let elkWorker = startWorker();
  onCleanup(() => elkWorker.worker.terminate());
  async function layOut(anchor: ToggleAnchor | null): Promise<void> {
    layoutRun += 1;
    const run = layoutRun;
    layingOut = true;
    // Placing the anchor measures the drawn layout, so its failure is the
    // layout's failure too.
    try {
      const { elk, failed } = elkWorker;
      // Read before the first await, so the key names what is placed even
      // when the open blocks change while ELK loads.
      const cache = placings();
      const blocks = tree();
      const opened = open();
      const { files, fileIndexes } = props;
      const key = [...opened].sort().join("\n");
      let next = cache.get(key);
      if (next === undefined) {
        next = await Promise.race([
          place(await elk, blocks, opened, files, fileIndexes),
          failed,
        ]);
      } else {
        // Map keeps insertion order: the first key is the least recently used.
        cache.delete(key);
      }
      cache.set(key, next);
      if (cache.size > KEPT_LAYOUTS) {
        cache.delete(expect(cache.keys().next().value));
      }
      if (run !== layoutRun) {
        return;
      }
      setLayoutError(null);
      stopGlide();
      setHovered(null);
      setPointerBlocks([]);
      setPlaced(next);
      if (anchor === null) {
        return;
      }
      const rectOf = (): DOMRect | undefined =>
        graphCanvas
          .querySelector(`[data-node="${CSS.escape(anchor.id)}"]`)
          ?.getBoundingClientRect();
      const after = expect(rectOf(), `${anchor.id} is not drawn.`);
      const current = offset();
      if (anchor.kind === "collapsed") {
        setOffset({
          x: current.x + anchor.x - after.left - after.width / 2,
          y: current.y + anchor.y - after.top - after.height / 2,
        });
        const landed = expect(rectOf(), `${anchor.id} is not drawn.`);
        assert(
          anchor.x >= landed.left &&
            anchor.x <= landed.right &&
            anchor.y >= landed.top &&
            anchor.y <= landed.bottom,
          `${anchor.id} did not land under the pointer.`,
        );
        const svg = expect(
          graphCanvas.querySelector<SVGSVGElement>("svg.structure-graph"),
          "The graph is not drawn.",
        );
        const point = new DOMPoint(anchor.x, anchor.y).matrixTransform(
          expect(
            svg.getScreenCTM(),
            "The graph has no screen transform.",
          ).inverse(),
        );
        setPointerBlocks(blocksAt(next, point.x, point.y));
        return;
      }
      // `after` is the header; the block's size comes from the layout.
      const block = expect(
        next.containers.find((entry) => entry.node.id === anchor.id),
        `${anchor.id} is not open.`,
      );
      const canvas = graphCanvas.getBoundingClientRect();
      // As for a selection: the visible part of a canvas running past the
      // viewport bottom.
      const bottom = Math.min(canvas.bottom, window.innerHeight);
      const axis = (from: number, to: number, at: number, size: number) =>
        size > to - from
          ? from + OPEN_MARGIN - at
          : (from + to - size) / 2 - at;
      setOffset({
        x:
          current.x +
          axis(canvas.left, canvas.right, after.left, block.width * zoom()),
        y:
          current.y +
          axis(canvas.top, bottom, after.top, block.height * zoom()),
      });
      // Its own top-left corner lies in it and the blocks around it only, never
      // in a block inside it.
      setPointerBlocks(blocksAt(next, block.x, block.y));
    } catch (error) {
      if (run === layoutRun) {
        setLayoutError(error);
      } else {
        toast.showError("Superseded structure layout failed", error);
      }
    } finally {
      if (run === layoutRun) {
        layingOut = false;
      }
    }
  }

  function relayoutWith(
    state: ReadonlySet<string>,
    anchor: ToggleAnchor | null,
  ) {
    setOpen(state);
    void layOut(anchor);
  }

  function toggle(node: BlockNode, event: MouseEvent): void {
    const next = new Set(open());
    const opened = !next.has(node.id);
    if (!opened) {
      next.delete(node.id);
      // A collapse that hides the selected item ends the selection.
      const shownId = selectedId();
      if (
        shownId !== null &&
        tree().nodes.get(shownId)?.chain.slice(0, -1).includes(node) === true
      ) {
        setSelected(null);
      }
    } else {
      next.add(node.id);
    }
    relayoutWith(
      next,
      opened
        ? { kind: "opened", id: node.id }
        : {
            kind: "collapsed",
            id: node.id,
            x: event.clientX,
            y: event.clientY,
          },
    );
  }

  const selectedId = (): string | null => {
    const current = selected();
    return current?.kind === "item" ? current.id : null;
  };

  // Centres the box in the canvas the opened panel has already narrowed.
  function selectItem(node: BlockNode): void {
    const box = expect(node.box, `${node.id} is not an item.`);
    if (selectedId() === box.id) {
      setSelected(null);
      return;
    }
    setSelected({ kind: "item", id: box.id, item: box.item, box: box.box });
    stopGlide();
    const shown = expect(selectedShown(), `${box.id} is not drawn.`);
    // An item shown by an open block is shown by its corner box.
    const at = expect(
      graphCanvas.querySelector(
        open().has(shown)
          ? `[data-corner="${CSS.escape(shown)}"]`
          : `[data-node="${CSS.escape(shown)}"]`,
      ),
      `${shown} is not drawn.`,
    ).getBoundingClientRect();
    const canvas = graphCanvas.getBoundingClientRect();
    // Before the page has scrolled the view into place, the canvas runs past
    // the viewport bottom; the centre is that of the part on screen.
    const bottom = Math.min(canvas.bottom, window.innerHeight);
    const dx = canvas.left + canvas.width / 2 - (at.left + at.width / 2);
    const dy = (canvas.top + bottom) / 2 - (at.top + at.height / 2);
    glideBy(dx, dy);
  }

  const selectedShown = createMemo((): string | null => {
    const id = selectedId();
    return id === null
      ? null
      : shownOf(
          expect(tree().nodes.get(id), `Selected ${id} is not in the tree.`),
          open(),
        ).id;
  });

  // The focused box is the hovered one (a corner box stands for its open
  // block), else the shown box holding the selected item. Its drawn
  // arrows stand out, and so do the boxes at their other ends.
  const focus = createMemo(() => {
    const layout = placed();
    const hoveredId = hovered();
    const pointed =
      hoveredId === null ? undefined : tree().nodes.get(hoveredId);
    const id =
      pointed === undefined ? selectedShown() : shownOf(pointed, open()).id;
    if (layout === null || id === null) {
      return null;
    }
    const ends = new Set<string>();
    for (const arrow of layout.arrows) {
      if (arrow.from.id === id || arrow.to.id === id) {
        ends.add(arrow.from.id === id ? arrow.to.id : arrow.from.id);
      }
    }
    return { id, ends };
  });
  // Reaches only the arrows of the blocks gaining and losing the focus: a
  // hover that reran a thousand arrows stalled its frame.
  const isFocus = createSelector(() => focus()?.id ?? null);

  const pickedArrow = (): string | null => {
    const current = selected();
    return current?.kind === "arrow" ? current.key : null;
  };

  const pickedSide = (): SideSelection | null => {
    const current = selected();
    return current?.kind === "side" ? current : null;
  };

  function arrowEnd(arrow: Arrow, side: "in" | "out"): BlockNode {
    return side === "in" ? arrow.to : arrow.from;
  }

  const outline = createMemo(() => {
    const layout = placed();
    const ids = pointerBlocks();
    if (layout === null) {
      return [];
    }
    return layout.containers.filter((entry) => ids.includes(entry.node.id));
  });

  function iconHref(icon: KindIcon): string {
    return `#${markerPrefix}-icon-${icon}`;
  }

  function fileMarking(node: BlockNode): string {
    const status = fileStatus(node, props.files, props.fileIndexes);
    return status === null ? "" : `file ${status}`;
  }

  // An item whose only change sem labels `cosmetic` keeps the modified
  // border and loses its tint.
  function cosmetic(box: GraphBox): boolean {
    return box.status === "modified" && box.item.labels.includes("cosmetic");
  }

  function kindIcon(
    lead: Lead,
    status: string | null,
    x: number,
    line: number,
  ): JSX.Element {
    return (
      <Show when={lead.icon} keyed>
        {(icon) => (
          <use
            class={`structure-kind-icon ${status ?? ""}`}
            href={iconHref(icon)}
            x={x + 10}
            y={line - 6.5}
            width="13"
            height="13"
          />
        )}
      </Show>
    );
  }

  function kindWord(lead: Lead): JSX.Element {
    return (
      <Show when={lead.word} keyed>
        {(word) => (
          <tspan class="structure-kind-word" dx="8">
            {word}
          </tspan>
        )}
      </Show>
    );
  }

  // `first` spaces the first count from the text before it on its line.
  function counts(parts: [string, string][], first: number): JSX.Element {
    return (
      <For each={parts}>
        {([status, text], at) => (
          <tspan
            class={`structure-count ${status}`}
            dx={at() === 0 ? first : 8}
          >
            {text}
          </tspan>
        )}
      </For>
    );
  }

  setOpen(startOpen(START_BUDGET));
  void layOut(null);

  return (
    <div
      class="structure-layout"
      classList={{ "structure-layout-selected": selected() !== null }}
    >
      {/* Arrowheads and kind icons for the legend and the graph, mounted
          before either. */}
      <svg class="structure-defs" width="0" height="0" aria-hidden="true">
        <defs>
          <For each={["added", "removed", "unchanged", "move"] as const}>
            {(status) => (
              <For each={["filled", "hollow", "open"] as const}>
                {(head) => (
                  <marker
                    id={`${markerPrefix}-${status}-${head}`}
                    class={`structure-marker ${status} ${head}`}
                    viewBox="0 0 10 10"
                    refX="9"
                    refY="5"
                    markerWidth="7"
                    markerHeight="7"
                    orient="auto-start-reverse"
                  >
                    <path
                      d={
                        head === "open"
                          ? "M0,0 L10,5 L0,10"
                          : "M0,0 L10,5 L0,10 z"
                      }
                    />
                  </marker>
                )}
              </For>
            )}
          </For>
          <For each={Object.entries(ICON_PATHS)}>
            {([icon, d]) => (
              <symbol id={`${markerPrefix}-icon-${icon}`} viewBox="0 0 16 16">
                <path
                  d={d}
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </symbol>
            )}
          </For>
        </defs>
      </svg>
      <div class="structure-main">
        {/* Sticky under the app header while the page scrolls the graph.
            One line, so opening the panel never moves the canvas. */}
        <header ref={graphHeader} class="structure-graph-header">
          <Select
            class="structure-engine-select"
            label="Engine"
            valueLabel={STRUCTURE_ENGINE}
            options={[{ value: "sem", label: "sem", description: null }]}
            selectedValue={STRUCTURE_ENGINE}
            disabled={false}
            onOpen={null}
            onChange={() =>
              assert(false, "sem is the one structural engine to choose.")
            }
            optionAction={null}
          />
          <OptionsPopover
            name="sem"
            subtitle="Engine options"
            triggerLabel="sem engine options"
            tooltip="sem options"
            badgeLabel="Engine options available"
            registerToggle={null}
          >
            <div class="engine-options-section">
              <Checkbox
                class="engine-options-checkbox"
                label="Hide cosmetic changes"
                description={
                  <>
                    Do not count an item as changed when sem labels its only
                    change <code>cosmetic</code>.
                  </>
                }
                checked={
                  expect(
                    preferences.data,
                    "The cosmetic option requires loaded preferences.",
                  ).sem_hide_cosmetic
                }
                busy={savePreferences.isPending}
                onToggle={(next) => {
                  const current = expect(
                    preferences.data,
                    "Changing an option requires loaded preferences.",
                  );
                  savePreferences.mutate({
                    profileId: props.profile?.id ?? null,
                    aggressiveFolds: current.aggressive_folds,
                    difftasticIgnoreComments:
                      current.difftastic_ignore_comments,
                    gumtreeMatcher: current.gumtree_matcher,
                    gitAlgorithm: current.git_algorithm,
                    gitIgnoreSpaceChange: current.git_ignore_space_change,
                    gitWordDiff: current.git_word_diff,
                    gitWordBoundary: current.git_word_boundary,
                    gitWordDiffRegex: current.git_word_diff_regex,
                    gitColorMoved: current.git_color_moved,
                    gitColorMovedWs: current.git_color_moved_ws,
                    semHideCosmetic: next,
                  });
                }}
              />
            </div>
          </OptionsPopover>
          <button
            type="button"
            class="structure-legend-trigger"
            title="Legend"
            aria-label="Legend"
            ref={legendTrigger}
            popovertarget={legendId}
          >
            ?
          </button>
          <div class="structure-blocks">
            <button type="button" onClick={() => relayoutWith(new Set(), null)}>
              Collapse all
            </button>
            <button
              type="button"
              onClick={() => relayoutWith(startOpen(Infinity), null)}
            >
              Open all
            </button>
          </div>
          <Show when={placed()} keyed>
            {(layout) => (
              <div class="structure-zoom" aria-label="Zoom">
                <button
                  type="button"
                  title="Zoom out"
                  onClick={() => zoomTo(zoom() - 0.1, layout)}
                >
                  −
                </button>
                <button
                  type="button"
                  class="structure-zoom-level"
                  title="Zoom to 100%"
                  onClick={() => zoomTo(1, layout)}
                >
                  {Math.round(zoom() * 100)}%
                </button>
                <button
                  type="button"
                  title="Zoom in"
                  onClick={() => zoomTo(zoom() + 0.1, layout)}
                >
                  +
                </button>
                <button
                  type="button"
                  title="Fit the whole graph"
                  onClick={() => {
                    zoomTo(fitScale(layout), layout);
                    setOffset({ x: 0, y: 0 });
                  }}
                >
                  Fit
                </button>
              </div>
            )}
          </Show>
        </header>
        {/* A light-dismiss popover in the top layer, so showing it moves
            nothing. */}
        <div
          ref={legend}
          id={legendId}
          class="structure-legend"
          popover="auto"
          on:beforetoggle={(event: ToggleEvent) => {
            if (event.newState === "open") {
              placeUnder(legendTrigger, legend);
            }
          }}
        >
          {/* Nothing in the graph has a tooltip, so this spells out every
              colour, icon and count glyph it draws. */}
          <section class="structure-legend-section statuses">
            <h4 class="structure-legend-heading">Item status</h4>
            <For
              each={
                [
                  ["added", "added"],
                  ["removed", "removed"],
                  ["modified", "modified"],
                  ["modified cosmetic", "cosmetic"],
                  ["renamed", "renamed"],
                  ["moved", "moved"],
                  ["unchanged", "source unchanged"],
                  ["far", "unchanged File"],
                ] as const
              }
            >
              {([status, text]) => (
                <span class={`structure-legend-box ${status}`}>{text}</span>
              )}
            </For>
          </section>
          <section class="structure-legend-section kinds">
            <h4 class="structure-legend-heading">Item kind</h4>
            <For
              each={
                [
                  "function",
                  "type",
                  "heading",
                  "variable",
                  "code",
                  "file",
                  "directory",
                ] as const
              }
            >
              {(icon) => (
                <>
                  <svg class="structure-legend-icon" aria-hidden="true">
                    <use href={iconHref(icon)} width="13" height="13" />
                  </svg>
                  <span>
                    {icon === "code"
                      ? "own code: free code, parent code"
                      : icon === "file"
                        ? "File"
                        : icon === "directory"
                          ? "directory"
                          : [...KIND_ICONS]
                              .filter(([, kind]) => kind === icon)
                              .map(([kind]) => kind)
                              .join(", ")}
                  </span>
                </>
              )}
            </For>
            <span class="structure-legend-wide">
              any other kind: its word after the name
            </span>
          </section>
          <section class="structure-legend-section counts">
            <h4 class="structure-legend-heading">Counts on a block</h4>
            <span>
              <span class="structure-legend-count added">+N</span>
              <span class="structure-legend-count modified">~N</span>
              <span class="structure-legend-count removed">−N</span>
              <span class="structure-legend-count renamed">→N</span>
              <span class="structure-legend-count moved">↗↘N</span>
            </span>
            <span>changed items below</span>
            <span class="structure-legend-count">○N</span>
            <span>quiet: unchanged items not drawn</span>
            <span class="structure-legend-count">⇢N</span>
            <span>changed relations inside</span>
          </section>
          <section class="structure-legend-section relations">
            <h4 class="structure-legend-heading">Relations</h4>
            <For
              each={
                [
                  ["added", "added relation"],
                  ["removed", "removed relation"],
                  ["move", "move"],
                ] as const
              }
            >
              {([status, text]) => (
                <>
                  <svg width="40" height="10" aria-hidden="true">
                    <path
                      class={`structure-edge ${status}`}
                      marker-end={marker(status, "calls")}
                      d="M2,5 L32,5"
                    />
                  </svg>
                  <span>{text}</span>
                </>
              )}
            </For>
            <For each={relationKinds}>
              {(kind) => (
                <>
                  <svg width="40" height="10" aria-hidden="true">
                    <path
                      class="structure-edge unchanged"
                      marker-end={marker("unchanged", kind)}
                      d="M2,5 L32,5"
                    />
                  </svg>
                  <span>{kind}</span>
                </>
              )}
            </For>
            <span class="structure-legend-wide">
              arrow number: relations merged
            </span>
          </section>
        </div>
        <Show when={layoutError() !== null}>
          <ErrorPanel
            title="Could not lay out the structure"
            error={layoutError()}
          >
            <RetryButton
              onRetry={() => {
                if (elkWorker.dead) {
                  elkWorker.worker.terminate();
                  elkWorker = startWorker();
                }
                void layOut(null);
              }}
            />
          </ErrorPanel>
        </Show>
        <Show when={placed() === null && layoutError() === null}>
          <p class="status">Laying out structure...</p>
        </Show>
        <div
          ref={graphCanvas}
          class="structure-canvas"
          onClick={() => setSelected(null)}
          on:click={{
            capture: true,
            handleEvent: (event: MouseEvent) => {
              if (swallowClick || layingOut) {
                swallowClick = false;
                event.stopPropagation();
              }
            },
          }}
          // Find-in-page scrolls even an overflow: hidden box to a match; the
          // offset alone places the graph, so that scroll is undone.
          onScroll={(event) => {
            event.currentTarget.scrollTop = 0;
            event.currentTarget.scrollLeft = 0;
          }}
          onPointerDown={(event) => {
            stopGlide();
            swallowClick = false;
            press =
              event.button === 0
                ? {
                    pointer: event.pointerId,
                    x: event.clientX,
                    y: event.clientY,
                    panning: false,
                  }
                : null;
          }}
          onPointerMove={(event) => {
            const layout = placed();
            if (
              press === null ||
              press.pointer !== event.pointerId ||
              layout === null
            ) {
              return;
            }
            const dx = event.clientX - press.x;
            const dy = event.clientY - press.y;
            if (!press.panning) {
              if (Math.hypot(dx, dy) < DRAG_START) {
                return;
              }
              press.panning = true;
              event.currentTarget.setPointerCapture(event.pointerId);
            }
            panBy(dx, dy, layout);
            press.x = event.clientX;
            press.y = event.clientY;
          }}
          onPointerUp={() => {
            swallowClick = press?.panning === true;
            press = null;
          }}
          onPointerCancel={() => {
            press = null;
          }}
          onWheel={(event) => {
            stopGlide();
            const layout = placed();
            if (layout === null) {
              return;
            }
            // Firefox reports a mouse wheel in lines.
            const unit = event.deltaMode === WheelEvent.DOM_DELTA_LINE ? 16 : 1;
            let dx = event.deltaX * unit;
            let dy = event.deltaY * unit;
            // A trackpad pinch arrives as ctrl+wheel.
            if (event.ctrlKey || event.metaKey) {
              event.preventDefault();
              const before = zoom();
              const after = zoomTo(before * Math.exp(-dy / 400), layout);
              // The graph scales from its top-left corner, so moving that
              // corner by the pointer's distance from it times the growth
              // keeps the point under the pointer.
              const corner = graphCanvas.getBoundingClientRect();
              const x = event.clientX - corner.left;
              const y = event.clientY - corner.top;
              const current = offset();
              setOffset({
                x: x - ((x - current.x) * after) / before,
                y: y - ((y - current.y) * after) / before,
              });
              return;
            }
            if (event.shiftKey && dx === 0) {
              dx = dy;
              dy = 0;
            }
            // Vertically the canvas is a scroll box nested in the page: going
            // down, the page scrolls until it cannot; going up, the canvas
            // pans until the graph's top reaches its top. The dominant axis
            // decides, so a sideways pan never scrolls the page.
            const vertical = Math.abs(dy) >= Math.abs(dx);
            const root = document.documentElement;
            if (
              vertical &&
              (dy > 0
                ? root.scrollHeight - window.innerHeight - window.scrollY >= 1
                : dy < 0 && offset().y >= 0)
            ) {
              return;
            }
            event.preventDefault();
            panBy(
              -dx,
              dy > 0 ? -dy : Math.min(-dy, Math.max(0, -offset().y)),
              layout,
            );
          }}
        >
          <Show when={placed()} keyed>
            {(layout) => (
              <svg
                class="structure-graph"
                classList={{ "structure-focusing": focus() !== null }}
                width={Math.ceil(layout.width * zoom())}
                height={Math.ceil(layout.height * zoom())}
                viewBox={`0 0 ${layout.width} ${layout.height}`}
                preserveAspectRatio="xMinYMin meet"
                style={{
                  transform: `translate(${offset().x}px, ${offset().y}px)`,
                }}
                role="img"
                aria-label="Structure graph"
                onPointerMove={(event) => {
                  // Found by geometry, so arrows and boxes drawn above an open
                  // block do not hide it.
                  const point = new DOMPoint(
                    event.clientX,
                    event.clientY,
                  ).matrixTransform(
                    expect(
                      event.currentTarget.getScreenCTM(),
                      "The graph has no screen transform.",
                    ).inverse(),
                  );
                  const ids = blocksAt(layout, point.x, point.y);
                  if (ids.join("\n") !== pointerBlocks().join("\n")) {
                    setPointerBlocks(ids);
                  }
                }}
                onPointerLeave={() => setPointerBlocks([])}
              >
                <For each={layout.containers}>
                  {(entry) => (
                    <rect
                      class={`structure-container depth-${entry.depth % 4} ${entry.node.box === null ? fileMarking(entry.node) : `item ${entry.node.box.status}`}`}
                      classList={{ far: entry.node.far }}
                      x={entry.x}
                      y={entry.y}
                      width={entry.width}
                      height={entry.height}
                      rx="6"
                    />
                  )}
                </For>
                <For each={layout.arrows}>
                  {(arrow) => {
                    // Picked itself, or listed by the picked strip of the box
                    // it reaches or leaves.
                    const picked = () => {
                      const side = pickedSide();
                      return (
                        pickedArrow() === arrow.key ||
                        (side !== null &&
                          arrowEnd(arrow, side.side).id === side.id)
                      );
                    };
                    return (
                      <g
                        class="structure-edge-group"
                        classList={{
                          focused:
                            isFocus(arrow.from.id) || isFocus(arrow.to.id),
                          picked: picked(),
                        }}
                        onClick={(event) => {
                          event.stopPropagation();
                          if (pickedArrow() === arrow.key) {
                            setSelected(null);
                            return;
                          }
                          setSelected({
                            kind: "arrow",
                            key: arrow.key,
                            from: expect(layout.names.get(arrow.from.id)),
                            to: expect(layout.names.get(arrow.to.id)),
                            status: arrow.status,
                            links: arrow.links,
                          });
                        }}
                      >
                        <path
                          class={`structure-edge ${arrow.status}`}
                          marker-end={marker(
                            arrow.status,
                            new Set(arrow.links.map((link) => link.kind))
                              .size === 1
                              ? expect(arrow.links[0]).kind
                              : "mixed",
                          )}
                          d={arrow.d}
                        />
                        <path class="structure-edge-hit" d={arrow.d} />
                        <Show when={arrow.links.length > 1}>
                          <rect
                            class="structure-edge-count-bg"
                            x={
                              arrow.mid.x -
                              (String(arrow.links.length).length * 7 + 8) / 2
                            }
                            y={arrow.mid.y - 7}
                            width={String(arrow.links.length).length * 7 + 8}
                            height="14"
                            rx="3"
                          />
                          <text
                            class={`structure-edge-count ${arrow.status}`}
                            x={arrow.mid.x}
                            y={arrow.mid.y + 4}
                            text-anchor="middle"
                          >
                            {arrow.links.length}
                          </text>
                        </Show>
                      </g>
                    );
                  }}
                </For>
                <For each={layout.containers}>
                  {(entry) => {
                    const lead = blockLead(entry.node);
                    return (
                      <g
                        class={`structure-header ${entry.node.box?.status ?? fileMarking(entry.node)}`}
                        classList={{
                          item: entry.node.box !== null,
                          cosmetic:
                            entry.node.box !== null && cosmetic(entry.node.box),
                          linked: focus()?.ends.has(entry.node.id) === true,
                        }}
                        data-node={entry.node.id}
                        onPointerEnter={() => {
                          if (entry.node.box !== null) {
                            setHovered(entry.node.id);
                          }
                        }}
                        onPointerLeave={() => setHovered(null)}
                        onClick={(event) => {
                          event.stopPropagation();
                          toggle(entry.node, event);
                        }}
                      >
                        <rect
                          x={entry.x}
                          y={entry.y}
                          width={entry.width}
                          height={HEADER_HEIGHT}
                          rx="6"
                        />
                        {kindIcon(
                          lead,
                          entry.node.box?.status ??
                            fileStatus(
                              entry.node,
                              props.files,
                              props.fileIndexes,
                            ),
                          entry.x,
                          entry.y + HEADER_HEIGHT / 2,
                        )}
                        <text
                          x={entry.x + nameInset(lead)}
                          y={entry.y + HEADER_HEIGHT / 2 + 4}
                        >
                          <tspan class="structure-header-name">
                            {entry.name}
                          </tspan>
                          {kindWord(lead)}
                          {counts(
                            countParts(
                              entry.node,
                              false,
                              props.files,
                              props.fileIndexes,
                            ),
                            10,
                          )}
                        </text>
                      </g>
                    );
                  }}
                </For>
                <For each={layout.containers}>
                  {(entry) => (
                    <Show when={cornerOf(entry.node)} keyed>
                      {(corner) => {
                        const box = expect(corner.item.box);
                        const x = entry.x + 12;
                        const y = corner.top
                          ? entry.y + HEADER_HEIGHT + 6
                          : entry.y + entry.height - 12 - BOX_HEIGHT;
                        return (
                          <g
                            class={`structure-box ${box.status}`}
                            classList={{
                              cosmetic: cosmetic(box),
                              selected: selectedId() === box.id,
                              focused: hovered() === corner.item.id,
                            }}
                            data-corner={entry.node.id}
                            onPointerEnter={() => setHovered(corner.item.id)}
                            onPointerLeave={() => setHovered(null)}
                            onClick={(event) => {
                              event.stopPropagation();
                              selectItem(corner.item);
                            }}
                          >
                            <rect
                              x={x}
                              y={y}
                              width={lineWidth(corner.label, corner.lead)}
                              height={BOX_HEIGHT}
                              rx="5"
                            />
                            {kindIcon(
                              corner.lead,
                              box.status,
                              x,
                              y + BOX_HEIGHT / 2,
                            )}
                            <text
                              class="structure-box-name"
                              x={x + nameInset(corner.lead)}
                              y={y + BOX_HEIGHT / 2 + 4}
                            >
                              {corner.label}
                            </text>
                          </g>
                        );
                      }}
                    </Show>
                  )}
                </For>
                <For each={layout.boxes}>
                  {(entry) => {
                    const node = entry.node;
                    const lead = blockLead(node);
                    const parts = countParts(
                      node,
                      true,
                      props.files,
                      props.fileIndexes,
                    );
                    const line =
                      entry.y + (parts.length === 0 ? entry.height / 2 : 14);
                    return (
                      <g
                        class={
                          node.box === null
                            ? `structure-block-box ${fileMarking(node)}`
                            : `structure-box ${node.box.status}`
                        }
                        classList={{
                          cosmetic: node.box !== null && cosmetic(node.box),
                          far: node.far,
                          empty:
                            node.box === null && node.children.length === 0,
                          selected: selectedShown() === node.id,
                          linked: focus()?.ends.has(node.id) === true,
                          focused: focus()?.id === node.id,
                        }}
                        data-node={node.id}
                        onPointerEnter={() => setHovered(node.id)}
                        onPointerLeave={() => setHovered(null)}
                        onClick={(event) => {
                          event.stopPropagation();
                          if (canOpen(node)) {
                            toggle(node, event);
                          } else if (node.box !== null) {
                            selectItem(node);
                          }
                        }}
                      >
                        <rect
                          x={entry.x}
                          y={entry.y}
                          width={entry.width}
                          height={entry.height}
                          rx={node.box === null ? 6 : 5}
                        />
                        {kindIcon(
                          lead,
                          node.box?.status ??
                            fileStatus(node, props.files, props.fileIndexes),
                          entry.x,
                          line,
                        )}
                        <text
                          class={
                            node.box === null
                              ? "structure-block-name"
                              : "structure-box-name"
                          }
                          x={entry.x + nameInset(lead)}
                          y={line + 4}
                        >
                          {entry.name}
                          {kindWord(lead)}
                        </text>
                        <Show when={parts.length > 0}>
                          <text
                            class="structure-counts-line"
                            x={entry.x + nameInset(lead)}
                            y={entry.y + 36}
                          >
                            {counts(parts, 0)}
                          </text>
                        </Show>
                      </g>
                    );
                  }}
                </For>
                <For each={layout.boxes}>
                  {(entry) => (
                    <For each={["in", "out"] as const}>
                      {(side) => {
                        const links = layout.arrows
                          .filter(
                            (arrow) => arrowEnd(arrow, side) === entry.node,
                          )
                          .flatMap((arrow) => arrow.links);
                        const picked = () =>
                          pickedSide()?.id === entry.node.id &&
                          pickedSide()?.side === side;
                        return (
                          <Show when={links.length > 0}>
                            <rect
                              class={`structure-strip ${side}`}
                              classList={{ picked: picked() }}
                              data-strip={`${side}:${entry.node.id}`}
                              x={
                                side === "in"
                                  ? entry.x + 2
                                  : entry.x + entry.width - 2 - STRIP_WIDTH
                              }
                              y={entry.y + 3}
                              width={STRIP_WIDTH}
                              height={entry.height - 6}
                              rx="2"
                              onPointerEnter={() => setHovered(entry.node.id)}
                              onPointerLeave={() => setHovered(null)}
                              onClick={(event) => {
                                event.stopPropagation();
                                if (picked()) {
                                  setSelected(null);
                                  return;
                                }
                                setSelected({
                                  kind: "side",
                                  id: entry.node.id,
                                  side,
                                  name: expect(layout.names.get(entry.node.id)),
                                  links,
                                });
                              }}
                            />
                          </Show>
                        );
                      }}
                    </For>
                  )}
                </For>
                {/* After the arrows, so the outline lies above them. */}
                <g class="structure-outline">
                  <For each={outline()}>
                    {(entry, at) => (
                      <g classList={{ inner: at() === outline().length - 1 }}>
                        <rect
                          class="structure-outline-header"
                          x={entry.x}
                          y={entry.y}
                          width={entry.width}
                          height={HEADER_HEIGHT}
                          rx="6"
                        />
                        <rect
                          class="structure-outline-border"
                          x={entry.x}
                          y={entry.y}
                          width={entry.width}
                          height={entry.height}
                          rx="6"
                        />
                      </g>
                    )}
                  </For>
                </g>
              </svg>
            )}
          </Show>
        </div>
      </div>
      <Show when={selected()} keyed>
        {(selection) =>
          selection.kind === "arrow" ? (
            <RelationsPanel
              heading={`${selection.links.length} ${
                selection.status === "move"
                  ? selection.links.length === 1
                    ? "move"
                    : "moves"
                  : `${selection.status} ${selection.links.length === 1 ? "relation" : "relations"}`
              }`}
              ends={`${selection.from} → ${selection.to}`}
              links={selection.links}
            />
          ) : selection.kind === "side" ? (
            <RelationsPanel
              heading={`${selection.links.length} ${selection.side === "in" ? "incoming" : "outgoing"} ${selection.links.length === 1 ? "relation" : "relations"}`}
              ends={
                selection.side === "in"
                  ? `→ ${selection.name}`
                  : `${selection.name} →`
              }
              links={selection.links}
            />
          ) : (
            <ItemDiffPanel
              selection={selection}
              statusText={boxStatusText(selection.item, selection.box)}
              path={boxSide(selection.item, selection.box).path}
              snapshotId={props.snapshotId}
              engine={props.engine}
              files={props.files}
              fileIndexes={props.fileIndexes}
              profile={props.profile}
              linePins={props.linePins}
            />
          )
        }
      </Show>
    </div>
  );
}

function RelationsPanel(props: {
  heading: string;
  ends: string;
  links: Link[];
}): JSX.Element {
  return (
    <aside class="structure-item-panel" aria-label="Relations">
      <header class="structure-item-header">
        <strong>{props.heading}</strong>
        <span class="structure-item-path">{props.ends}</span>
      </header>
      <div class="structure-item-body">
        <ol class="structure-link-list">
          <For each={props.links}>
            {(link) => (
              <li>
                <span class="structure-link-item">{link.source.item.name}</span>{" "}
                <span class="structure-link-file">{link.source.path}</span> →{" "}
                <span class="structure-link-item">{link.target.item.name}</span>{" "}
                <span class="structure-link-file">{link.target.path}</span>
                <br />
                <span class={`structure-link-meta ${link.status}`}>
                  {link.status === "move"
                    ? "moved"
                    : `${link.kind}, ${link.status}`}
                </span>
              </li>
            )}
          </For>
        </ol>
      </div>
    </aside>
  );
}

/**
 * Drawn by the File grid with real line numbers, so review markers, Comment
 * input and line pins act on the same File lines as in the lane.
 */
function ItemDiffPanel(props: {
  selection: ItemSelection;
  statusText: string;
  path: string;
  snapshotId: string;
  engine: EngineConfig;
  files: readonly ManifestFile[];
  fileIndexes: SideFileIndexes;
  profile: StoredProfile | null;
  linePins: LinePins;
}): JSX.Element {
  const item = props.selection.item;
  // The sides the box shows: a moved item's out box its old side, its in box
  // its new side, any other box every side the item has.
  const oldSide = props.selection.box === "new" ? null : item.old;
  const newSide = props.selection.box === "old" ? null : item.new;
  // The manifest File holding the box's sides, none for an item of an
  // unchanged File; a box with both sides names one File.
  const fileIndex = (): number | undefined => {
    const byOld =
      oldSide === null ? undefined : props.fileIndexes.old.get(oldSide.path);
    const byNew =
      newSide === null ? undefined : props.fileIndexes.new.get(newSide.path);
    assert(
      oldSide === null || newSide === null || byOld === byNew,
      "A box's two sides name one manifest File.",
    );
    return byOld ?? byNew;
  };
  return (
    <aside class="structure-item-panel" aria-label="Item diff">
      <header class="structure-item-header">
        <strong>{item.name}</strong>
        <span class="structure-item-status">{props.statusText}</span>
        <span class="structure-item-path">{props.path}</span>
      </header>
      <div class="structure-item-body">
        <Show
          when={fileIndex() !== undefined}
          fallback={
            <p class="empty structure-item-note">
              This item lies in an unchanged File, so it has no diff.
            </p>
          }
        >
          <ItemDiff
            oldSide={oldSide}
            newSide={newSide}
            file={props.files[expect(fileIndex())]}
            fileIndex={expect(fileIndex())}
            snapshotId={props.snapshotId}
            engine={props.engine}
            profile={props.profile}
            linePins={props.linePins}
          />
        </Show>
      </div>
    </aside>
  );
}

/**
 * A fold hint lying inside one run is kept, moved to the run's rows, unless it
 * covers that whole run.
 */
function ItemDiff(props: {
  oldSide: StructureItemSide | null;
  newSide: StructureItemSide | null;
  file: ManifestFile;
  fileIndex: number;
  snapshotId: string;
  engine: EngineConfig;
  profile: StoredProfile | null;
  linePins: LinePins;
}): JSX.Element {
  const diff = createQuery(() =>
    api.changeSet.file(
      props.engine,
      props.snapshotId,
      props.file.entry,
      "bounded",
    ),
  );
  // The review boundary mounted this view only after preferences loaded.
  const preferences = createQuery(() =>
    api.profile.preferences(props.profile?.id ?? null),
  );
  return (
    <>
      <Show when={diff.isPending}>
        <p class="status">Loading item diff...</p>
      </Show>
      <Show when={diff.error} keyed>
        {(error) => (
          <ErrorPanel title="Failed to load item diff" error={error}>
            <RetryButton onRetry={() => void diff.refetch()} />
          </ErrorPanel>
        )}
      </Show>
      <Show when={diff.data} keyed>
        {(response) => {
          const bay =
            response.frames.length === 1 && response.frames[0].bays.length === 1
              ? response.frames[0].bays[0]
              : null;
          const content = bay?.kind_data;
          if (
            bay === null ||
            bay.bay_key !== FLATFILE_BAY_KEY ||
            content?.kind !== "text"
          ) {
            return (
              <p class="empty structure-item-note">
                {response.display_name} is not plain text, so its items have no
                line diff.
              </p>
            );
          }
          const covers = (
            side: StructureItemSide | null,
            line: number | null,
          ) =>
            side !== null &&
            line !== null &&
            side.ranges.some(([start, end]) => start <= line && line <= end);
          // Runs of kept rows as half-open ranges of the File's rows.
          const runs: { start: number; end: number }[] = [];
          content.rows.forEach((row, index) => {
            if (
              !covers(props.oldSide, row.left_no) &&
              !covers(props.newSide, row.right_no)
            ) {
              return;
            }
            const last = runs.at(-1);
            if (last !== undefined && last.end === index) {
              last.end += 1;
            } else {
              runs.push({ start: index, end: index + 1 });
            }
          });
          // Each run's grid while it is mounted, by run index.
          const grids: (TextGrid | null)[] = runs.map(() => null);
          return (
            <For each={runs}>
              {(run, index) => (
                <>
                  <Show when={index() > 0}>
                    <div class="structure-item-gap">
                      {(() => {
                        const skipped = run.start - runs[index() - 1].end;
                        return `${skipped} ${skipped === 1 ? "line" : "lines"} skipped`;
                      })()}
                    </div>
                  </Show>
                  <TextDiffGrid
                    reviewFile={{
                      left_path: response.left_path,
                      right_path: response.right_path,
                    }}
                    fileIndex={props.fileIndex}
                    bayKey={bay.bay_key}
                    contentLabel={bay.label}
                    leftLabel={content.left_label}
                    rightLabel={content.right_label}
                    rows={content.rows.slice(run.start, run.end)}
                    foldHints={content.fold_hints.flatMap((hint) =>
                      run.start <= hint.start_row &&
                      hint.end_row <= run.end &&
                      !(
                        run.start === hint.start_row && run.end === hint.end_row
                      )
                        ? [
                            {
                              ...hint,
                              start_row: hint.start_row - run.start,
                              end_row: hint.end_row - run.start,
                            },
                          ]
                        : [],
                    )}
                    interleaveInlineRows={content.interleave_inline_rows}
                    // The panel is narrow, and this view has no split/inline
                    // choice.
                    viewMode="inline"
                    aggressiveFolds={
                      expect(
                        preferences.data,
                        "Item diffs require loaded preferences.",
                      ).aggressive_folds
                    }
                    linePins={props.linePins}
                    // The runs read as one diff under one header.
                    header={index() === 0}
                    // The other end is revealed only when a run of this
                    // panel shows it; the File lane is not mounted here.
                    onMoveClick={async (side, line) => {
                      const target = runs.findIndex((other) =>
                        content.rows
                          .slice(other.start, other.end)
                          .some(
                            (row) =>
                              (side === "left" ? row.left_no : row.right_no) ===
                              line,
                          ),
                      );
                      if (target !== -1) {
                        const cell = expect(
                          expect(
                            grids[target],
                            "A run's grid is mounted with the panel.",
                          ).revealLine(side, line),
                          "A run reveals a line among its rows.",
                        );
                        cell.row.scrollIntoView({ block: "center" });
                      }
                    }}
                    onGrid={(grid) => {
                      grids[index()] = grid;
                    }}
                  />
                </>
              )}
            </For>
          );
        }}
      </Show>
    </>
  );
}
