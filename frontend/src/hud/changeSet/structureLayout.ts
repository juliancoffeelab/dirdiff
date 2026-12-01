// Every ELK result is asserted, so a layout ELK cannot complete throws
// instead of drawing a partial graph.
import type { ELK, ElkNode } from "elkjs/lib/elk-api";
import type { ManifestFile } from "../../api/api";
import { assert, expect } from "../../utils";
import {
  blockLead,
  cornerOf,
  countParts,
  isOpen,
  shownOf,
  type BlockNode,
  type BlockTree,
  type GraphBox,
  type Lead,
  type Link,
  type SideFileIndexes,
} from "./structureBlocks";

/**
 * One drawn arrow: every link whose ends' innermost visible boxes are `from`
 * and `to`, with one status. `key` names it across layouts.
 */
export type Arrow = {
  key: string;
  from: BlockNode;
  to: BlockNode;
  status: Link["status"];
  links: Link[];
};

type Rect = { x: number; y: number; width: number; height: number };

/** `containers` lists outer blocks before inner ones. */
export type PlacedGraph = {
  width: number;
  height: number;
  containers: (Rect & { node: BlockNode; depth: number; name: string })[];
  boxes: (Rect & { node: BlockNode; name: string })[];
  arrows: (Arrow & { d: string; mid: { x: number; y: number } })[];
  names: Map<string, string>;
};

// A box of one line (its name), and a collapsed block of two (its name and
// its counts).
export const BOX_HEIGHT = 26;
const BLOCK_HEIGHT = 46;
export const HEADER_HEIGHT = 26;

// Room below an open block's header, and above its bottom edge, for its
// corner box: a box and the space ELK keeps between nodes.
const CORNER_ROOM = BOX_HEIGHT + 12;

// Where a box's or header's name starts, from its left edge: after the room
// an in strip takes, and its kind icon.
export function nameInset(lead: Lead): number {
  return 10 + (lead.icon === null ? 0 : 17);
}

// Estimated advance of one character: a box name is set in 12px monospace
// (`.structure-box-name`); kind words and counts in the 11px UI font
// (`.structure-kind-word`, `.structure-counts-line`).
const MONO_12PX_CHAR_WIDTH = 7.3;
const UI_11PX_CHAR_WIDTH = 6.6;

// The width of a box's first line: its lead, `name`, and the kind word after
// it, with the room an out strip takes.
export function lineWidth(name: string, lead: Lead): number {
  return Math.ceil(
    nameInset(lead) +
      name.length * MONO_12PX_CHAR_WIDTH +
      (lead.word === null ? 0 : lead.word.length * UI_11PX_CHAR_WIDTH + 8) +
      14,
  );
}

// Outer first.
export function blocksAt(layout: PlacedGraph, x: number, y: number): string[] {
  return layout.containers
    .filter(
      (entry) =>
        x >= entry.x &&
        x <= entry.x + entry.width &&
        y >= entry.y &&
        y <= entry.y + entry.height,
    )
    .map((entry) => entry.node.id);
}

export async function place(
  elk: ELK,
  current: BlockTree,
  state: ReadonlySet<string>,
  files: readonly ManifestFile[],
  fileIndexes: SideFileIndexes,
): Promise<PlacedGraph> {
  function partsWidth(parts: [string, string][]): number {
    return parts.reduce(
      (width, [, text]) => width + text.length * UI_11PX_CHAR_WIDTH + 8,
      0,
    );
  }
  const visibleOf = (box: GraphBox): BlockNode =>
    shownOf(
      expect(current.nodes.get(box.id), `${box.id} has no block.`),
      state,
    );
  const merged = new Map<string, Arrow>();
  for (const link of current.links) {
    const from = visibleOf(link.source);
    const to = visibleOf(link.target);
    // Only a relation of an item with itself, shown by that item's own
    // box or open block (every block above it open), is a loop; any other
    // with one shown box at both ends hides in it.
    if (
      from === to &&
      (link.source.id !== link.target.id ||
        expect(current.nodes.get(link.source.id))
          .chain.slice(0, -1)
          .some((block) => !isOpen(block, state)))
    ) {
      continue;
    }
    const key = `${from.id}\n${to.id}\n${link.status}`;
    const arrow = merged.get(key);
    if (arrow === undefined) {
      merged.set(key, { key, from, to, status: link.status, links: [link] });
    } else {
      arrow.links.push(link);
    }
  }
  const arrows = [...merged.values()];

  const shown: BlockNode[] = [];
  (function visit(node: BlockNode) {
    for (const child of node.children) {
      if (node.freeCode === child) {
        continue;
      }
      shown.push(child);
      if (isOpen(child, state)) {
        visit(child);
      }
    }
  })(current.root);
  // A shown name is the block's own name, widened (path segments for a
  // directory or File, enclosing blocks for an item) until no other shown
  // block shows the same text.
  const names = new Map<string, string>();
  {
    // "free code" is never widened: the chain it ends names it.
    const plain = (node: BlockNode): boolean =>
      node.box?.item.kind === "free-code";
    const nameAt = (node: BlockNode, widen: number): string => {
      if (plain(node)) {
        return node.name;
      }
      if (node.kind === "item") {
        return [
          ...node.chain
            .slice(0, -1)
            .slice(-widen)
            .map((up) => up.name),
          node.name,
        ]
          .slice(widen === 0 ? -1 : 0)
          .join(" › ");
      }
      const own = node.name.replace(/\/$/, "").split("/").length;
      const segments = node.path.split("/");
      return `${segments.slice(-(own + widen)).join("/")}${node.kind === "directory" ? "/" : ""}`;
    };
    const room = (node: BlockNode, widen: number): boolean =>
      plain(node)
        ? false
        : node.kind === "item"
          ? widen < node.chain.length - 1
          : widen <
            node.path.split("/").length -
              node.name.replace(/\/$/, "").split("/").length;
    const widen = new Map(shown.map((node) => [node.id, 0]));
    for (let again = true; again; ) {
      again = false;
      const byText = new Map<string, BlockNode[]>();
      for (const node of shown) {
        // A chain from a File is named by the File, its items following.
        const text = nameAt(node.file ?? node, expect(widen.get(node.id)));
        byText.set(text, [...(byText.get(text) ?? []), node]);
      }
      for (const [text, same] of byText) {
        const wider = same.filter((node) =>
          room(node.file ?? node, expect(widen.get(node.id))),
        );
        if (same.length > 1 && wider.length > 0) {
          again = true;
          for (const node of wider) {
            widen.set(node.id, expect(widen.get(node.id)) + 1);
          }
        } else {
          for (const node of same) {
            names.set(node.id, text);
          }
        }
      }
    }
  }

  const shownName = (node: BlockNode): string => {
    const name = expect(names.get(node.id));
    return node.file === null ? name : `${name} › ${node.name}`;
  };
  const elkById = new Map<string, ElkNode>();
  const elkNode = (node: BlockNode): ElkNode => {
    const lead = blockLead(node);
    let shape: ElkNode;
    if (isOpen(node, state)) {
      const header =
        lineWidth(shownName(node), lead) +
        partsWidth(countParts(node, false, files, fileIndexes)) +
        16;
      const corner = cornerOf(node);
      const top = HEADER_HEIGHT + 6 + (corner?.top === true ? CORNER_ROOM : 0);
      const bottom = 12 + (corner?.top === false ? CORNER_ROOM : 0);
      shape = {
        id: node.id,
        layoutOptions: {
          // The padding reserves the corner box's room, so no child or
          // arrow inside the block reaches it.
          "elk.padding": `[top=${top},left=12,bottom=${bottom},right=12]`,
          "elk.nodeSize.constraints": "MINIMUM_SIZE",
          "elk.nodeSize.minimum": `(${Math.ceil(
            Math.max(
              header,
              corner === null ? 0 : lineWidth(corner.label, corner.lead) + 24,
            ),
          )}, 40)`,
        },
        children: node.children
          .filter((child) => child !== node.freeCode)
          .map(elkNode),
        edges: [],
      };
    } else {
      const parts = countParts(node, true, files, fileIndexes);
      shape = {
        id: node.id,
        width: Math.ceil(
          Math.max(
            lineWidth(shownName(node), lead),
            nameInset(lead) + partsWidth(parts) + 6,
          ),
        ),
        height: parts.length === 0 ? BOX_HEIGHT : BLOCK_HEIGHT,
      };
    }
    elkById.set(node.id, shape);
    return shape;
  };
  const root: ElkNode = {
    id: current.root.id,
    layoutOptions: {
      "elk.algorithm": "layered",
      "elk.direction": "RIGHT",
      "elk.hierarchyHandling": "INCLUDE_CHILDREN",
      "elk.layered.spacing.nodeNodeBetweenLayers": "50",
      "elk.spacing.nodeNode": "12",
      "elk.spacing.edgeEdge": "6",
      "elk.padding": "[top=14,left=14,bottom=14,right=14]",
    },
    children: current.root.children.map(elkNode),
    edges: [],
  };
  elkById.set(root.id, root);
  // An arrow sits in the lowest open block holding both its ends (the open
  // end itself when it holds the other; a loop sits beside its box), and
  // ELK reports its points relative to that block.
  arrows.forEach((arrow, at) => {
    let container = current.root;
    if (arrow.from === arrow.to) {
      container = expect(arrow.from.parent);
    } else {
      for (let level = 0; level < arrow.from.chain.length; level++) {
        const block = expect(arrow.from.chain[level]);
        if (block !== arrow.to.chain[level]) {
          break;
        }
        container = block;
      }
    }
    expect(elkById.get(container.id)?.edges).push({
      id: `arrow:${at}`,
      sources: [arrow.from.id],
      targets: [arrow.to.id],
    });
  });
  const out = await elk.layout(root);

  function rect(shape: ElkNode, ox: number, oy: number): Rect {
    return {
      x: ox + expect(shape.x, `ELK placed ${shape.id} without x.`),
      y: oy + expect(shape.y, `ELK placed ${shape.id} without y.`),
      width: expect(shape.width, `ELK sized ${shape.id} without width.`),
      height: expect(shape.height, `ELK sized ${shape.id} without height.`),
    };
  }
  const placedGraph: PlacedGraph = {
    width: expect(out.width, "ELK returned no width."),
    height: expect(out.height, "ELK returned no height."),
    containers: [],
    boxes: [],
    arrows: [],
    names,
  };
  (function walk(shape: ElkNode, ox: number, oy: number, depth: number) {
    for (const edge of shape.edges ?? []) {
      const arrow = expect(
        arrows[Number(edge.id.slice("arrow:".length))],
        `ELK returned unknown edge ${edge.id}.`,
      );
      const points = expect(edge.sections, `ELK did not route ${edge.id}.`)
        .flatMap((section) => [
          section.startPoint,
          ...(section.bendPoints ?? []),
          section.endPoint,
        ])
        .map((point) => ({ x: point.x + ox, y: point.y + oy }));
      let longest = -1;
      let mid = expect(points[0], `ELK routed ${edge.id} without points.`);
      for (let at = 1; at < points.length; at++) {
        const start = expect(points[at - 1]);
        const end = expect(points[at]);
        const length = Math.hypot(end.x - start.x, end.y - start.y);
        if (length > longest) {
          longest = length;
          mid = { x: (start.x + end.x) / 2, y: (start.y + end.y) / 2 };
        }
      }
      placedGraph.arrows.push({
        ...arrow,
        d: points
          .map((point, at) => `${at === 0 ? "M" : "L"}${point.x},${point.y}`)
          .join(" "),
        mid,
      });
    }
    for (const child of shape.children ?? []) {
      const node = expect(
        current.nodes.get(child.id),
        `ELK placed unknown block ${child.id}.`,
      );
      const at = rect(child, ox, oy);
      const name = shownName(node);
      if (isOpen(node, state)) {
        placedGraph.containers.push({ ...at, node, depth, name });
        walk(child, at.x, at.y, depth + 1);
      } else {
        placedGraph.boxes.push({ ...at, node, name });
      }
    }
  })(out, 0, 0, 0);
  assert(
    placedGraph.containers.length + placedGraph.boxes.length === shown.length,
    "ELK dropped a block.",
  );
  assert(
    placedGraph.arrows.length === arrows.length,
    "ELK returned a different edge count.",
  );
  return placedGraph;
}
