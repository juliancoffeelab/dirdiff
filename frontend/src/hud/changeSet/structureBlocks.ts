// Every relation end and parent is asserted, so a record that cannot be
// drawn throws instead of building a partial tree.
import type {
  ManifestFile,
  SnapshotStructure,
  StructureBox,
  StructureItem,
  StructureItemSide,
  StructureRelation,
} from "../../api/api";
import { assert, expect } from "../../utils";

export type Structure = Extract<SnapshotStructure, { kind: "structure" }>;

/**
 * A moved item's two boxes are both `moved`; an unfollowed item's box is
 * `unchanged`; otherwise the first of added, removed, renamed, modified, and
 * `moved` for a `reordered` label, holds.
 */
type BoxStatus =
  | "added"
  | "removed"
  | "moved"
  | "renamed"
  | "modified"
  | "unchanged";

/** In display order. */
const COUNTED = ["added", "modified", "removed", "renamed", "moved"] as const;
type CountedStatus = (typeof COUNTED)[number];

/**
 * A moved item has an `old` ("moved out") and a `new` ("moved in") box, every
 * other item one `both` box. `path` is the File of the side the box shows.
 */
export type GraphBox = {
  id: string;
  item: StructureItem;
  box: StructureBox;
  path: string;
  status: BoxStatus;
};

/**
 * A corner box (an item's "parent code", a File's `freeCode`) is drawn in
 * room the block's padding reserves, not laid out by ELK; it selects its item,
 * and the item's relations end at the open block. `counts` holds the item
 * keys below the block per status (for an item, strictly below it); `inside`
 * is the number of changed relations it hides while collapsed. `far` marks a
 * block of unchanged Files only; `quiet` counts a changed File's undrawn
 * items. `file` is the File a merged chain of items starts at, if it does.
 */
export type BlockNode = {
  id: string;
  kind: "directory" | "file" | "item";
  name: string;
  path: string;
  parent: BlockNode | null;
  children: BlockNode[];
  chain: BlockNode[];
  box: GraphBox | null;
  far: boolean;
  quiet: number;
  counts: Record<CountedStatus, Set<string>>;
  inside: number;
  file: BlockNode | null;
  parentCode: boolean;
  freeCode: BlockNode | null;
};

/**
 * One changed relation, or the move from a moved item's out box to its in
 * box (`status` "move"), between two drawn boxes.
 */
export type Link = {
  source: GraphBox;
  target: GraphBox;
  kind: string;
  status: StructureRelation["status"] | "move";
};

/** `root` is never drawn. */
export type BlockTree = {
  root: BlockNode;
  nodes: Map<string, BlockNode>;
  links: Link[];
};

/**
 * Renames are detected but copies never are, so a path names at most one File
 * on its side.
 */
export type SideFileIndexes = {
  old: ReadonlyMap<string, number>;
  new: ReadonlyMap<string, number>;
};

export function boxSide(
  item: StructureItem,
  box: StructureBox,
): StructureItemSide {
  if (box === "old") {
    return expect(item.old, `Moved item ${item.key} has an old side.`);
  }
  if (box === "new") {
    return expect(item.new, `Moved item ${item.key} has a new side.`);
  }
  return expect(item.new ?? item.old, `Item ${item.key} has no side.`);
}

export function boxStatusText(item: StructureItem, box: StructureBox): string {
  const parts: string[] = [];
  if (item.unfollowed) {
    parts.push(
      "sem's output cannot follow this item across the change (same-named items in one file)",
    );
  } else if (box === "old") {
    parts.push("moved out");
  } else if (item.old === null) {
    parts.push("added");
  } else if (item.new === null) {
    parts.push("removed");
  } else {
    if (box === "new") {
      parts.push("moved in");
    }
    if (item.renamed) {
      parts.push(
        `renamed from ${expect(item.old_name, "Renamed item lacks its old name.")}`,
      );
    }
    if (item.modified) {
      parts.push("modified");
    }
    if (parts.length === 0) {
      parts.push("source unchanged");
    }
  }
  return [item.kind, ...parts, ...item.labels].join(" · ");
}

export function canOpen(node: BlockNode): boolean {
  return node.children.length > 0;
}

export function isOpen(node: BlockNode, state: ReadonlySet<string>): boolean {
  return canOpen(node) && state.has(node.id);
}

// A collapsed free code item is shown by its open File's corner box.
export function shownOf(
  node: BlockNode,
  state: ReadonlySet<string>,
): BlockNode {
  const collapsed = node.chain.find((block) => !isOpen(block, state));
  if (collapsed === undefined) {
    return node;
  }
  return collapsed.parent?.freeCode === collapsed
    ? collapsed.parent
    : collapsed;
}

export function buildBlockTree(
  structure: Structure,
  fileIndexes: SideFileIndexes,
): BlockTree {
  const items = new Map(structure.items.map((item) => [item.key, item]));
  function itemPath(item: StructureItem): string {
    return expect(item.new ?? item.old, `Item ${item.key} has no side.`).path;
  }
  // An item of a File the Snapshot captured; any other is a far item.
  function inChangedFile(item: StructureItem): boolean {
    return (
      (item.old !== null && fileIndexes.old.has(item.old.path)) ||
      (item.new !== null && fileIndexes.new.has(item.new.path))
    );
  }

  function relationBoxId(key: string, status: StructureRelation["status"]) {
    const item = expect(items.get(key), `Relation names unknown item ${key}.`);
    if (!item.moved) {
      return `both:${key}`;
    }
    return status === "removed" ? `old:${key}` : `new:${key}`;
  }

  function boxStatus(item: StructureItem, box: StructureBox): BoxStatus {
    if (box !== "both") {
      return "moved";
    }
    if (item.unfollowed) {
      return "unchanged";
    }
    if (item.old === null) {
      return "added";
    }
    if (item.new === null) {
      return "removed";
    }
    if (item.renamed) {
      return "renamed";
    }
    if (item.modified) {
      return "modified";
    }
    return item.labels.includes("reordered") ? "moved" : "unchanged";
  }

  const drawnKeys = new Set<string>();
  for (const item of structure.items) {
    if (!inChangedFile(item)) {
      // A far item lies in an unchanged File, so its source cannot change.
      assert(
        (item.unfollowed || (item.old !== null && item.new !== null)) &&
          !item.moved &&
          !item.renamed &&
          !item.modified,
        `Far item ${item.key} reports a change.`,
      );
      continue;
    }
    if (
      ((item.old === null || item.new === null) && !item.unfollowed) ||
      item.moved ||
      item.renamed ||
      item.modified ||
      item.labels.includes("reordered")
    ) {
      drawnKeys.add(item.key);
    }
  }
  const changedRelations = structure.relations.filter(
    (relation) => relation.status === "added" || relation.status === "removed",
  );
  for (const relation of changedRelations) {
    drawnKeys.add(relation.source);
    drawnKeys.add(relation.target);
  }
  const ends = new Set(
    changedRelations.flatMap((relation) => [
      relationBoxId(relation.source, relation.status),
      relationBoxId(relation.target, relation.status),
    ]),
  );
  // Every ancestor of a drawn item is drawn, with its own status, so an
  // item always sits in the box of the item enclosing it.
  const pending = [...drawnKeys];
  while (pending.length > 0) {
    const item = expect(items.get(expect(pending.pop())));
    for (const side of [item.old, item.new]) {
      if (side?.parent != null && !drawnKeys.has(side.parent)) {
        drawnKeys.add(side.parent);
        pending.push(side.parent);
      }
    }
  }

  function emptyCounts(): Record<CountedStatus, Set<string>> {
    return {
      added: new Set(),
      modified: new Set(),
      removed: new Set(),
      renamed: new Set(),
      moved: new Set(),
    };
  }
  function createNode(
    id: string,
    kind: BlockNode["kind"],
    name: string,
    path: string,
    parent: BlockNode | null,
  ): BlockNode {
    const node: BlockNode = {
      id,
      kind,
      name,
      path,
      parent,
      children: [],
      chain: [],
      box: null,
      far: false,
      quiet: 0,
      counts: emptyCounts(),
      inside: 0,
      file: null,
      parentCode: false,
      freeCode: null,
    };
    parent?.children.push(node);
    return node;
  }
  const root = createNode("root", "directory", "", "", null);
  const directories = new Map<string, BlockNode>([["", root]]);
  function directory(path: string): BlockNode {
    const existing = directories.get(path);
    if (existing !== undefined) {
      return existing;
    }
    const slash = path.lastIndexOf("/");
    const created = createNode(
      `dir:${path}`,
      "directory",
      `${path.slice(slash + 1)}/`,
      path,
      directory(slash < 0 ? "" : path.slice(0, slash)),
    );
    directories.set(path, created);
    return created;
  }
  const files = new Map<string, BlockNode>();
  function file(path: string, far: boolean): BlockNode {
    const existing = files.get(path);
    if (existing !== undefined) {
      assert(
        existing.far === far,
        `${path} holds items of changed and unchanged Files.`,
      );
      return existing;
    }
    const slash = path.lastIndexOf("/");
    const created = createNode(
      `file:${path}`,
      "file",
      path.slice(slash + 1),
      path,
      directory(slash < 0 ? "" : path.slice(0, slash)),
    );
    created.far = far;
    files.set(path, created);
    return created;
  }

  const boxes = new Map<string, GraphBox>();
  for (const item of structure.items) {
    if (!drawnKeys.has(item.key)) {
      if (inChangedFile(item)) {
        file(itemPath(item), false).quiet += 1;
      }
      continue;
    }
    for (const box of item.moved
      ? (["old", "new"] as const)
      : (["both"] as const)) {
      const id = `${box}:${item.key}`;
      boxes.set(id, {
        id,
        item,
        box,
        path: boxSide(item, box).path,
        status: boxStatus(item, box),
      });
    }
  }
  const nodes = new Map<string, BlockNode>();
  for (const box of boxes.values()) {
    const node = createNode(box.id, "item", box.item.name, box.path, null);
    node.box = box;
    nodes.set(box.id, node);
  }
  for (const node of nodes.values()) {
    const box = expect(node.box);
    const parentKey = boxSide(box.item, box.box).parent;
    let parent: BlockNode;
    if (parentKey === null) {
      parent = file(box.path, !inChangedFile(box.item));
    } else {
      const parentItem = expect(
        items.get(parentKey),
        `Item ${box.item.key} names a missing parent ${parentKey}.`,
      );
      const parentBox = !parentItem.moved
        ? "both"
        : box.box === "old" || box.item.new === null
          ? "old"
          : "new";
      parent = expect(
        nodes.get(`${parentBox}:${parentKey}`),
        `The parent of ${box.id} is not drawn.`,
      );
      assert(
        parent.path === box.path,
        `${box.id} and its parent lie in different Files.`,
      );
    }
    node.parent = parent;
    parent.children.push(node);
  }

  // A block holding one block merges with it into one, named by the chain:
  // directories each holding one directory and no Files; a File holding one
  // item, and an unchanged item without changed relations of its own
  // holding one item, into the innermost item.
  function merge(node: BlockNode): void {
    node.children = node.children.map((child) => {
      let block = child;
      for (;;) {
        const only = block.children[0];
        if (block.children.length !== 1 || only === undefined) {
          break;
        }
        if (block.kind === "directory") {
          if (only.kind !== "directory") {
            break;
          }
          only.name = `${block.name}${only.name}`;
        } else if (block.kind === "file") {
          only.file = block;
        } else if (
          expect(block.box).status === "unchanged" &&
          !ends.has(block.id)
        ) {
          only.name = `${block.name} › ${only.name}`;
          only.file = block.file;
          nodes.delete(block.id);
        } else {
          break;
        }
        only.far = block.far;
        only.quiet = block.quiet;
        only.parent = node;
        block = only;
      }
      merge(block);
      return block;
    });
  }
  merge(root);
  // An open item shows a "parent code" box only where its own code tells
  // something: it is changed, a changed relation ends at it, or a changed
  // item below it lies within its line ranges (sem gives a markdown heading
  // only its own lines, so its subheadings never do).
  for (const node of [...nodes.values()]) {
    if (node.children.length === 0) {
      continue;
    }
    const box = expect(node.box);
    let shows = box.status !== "unchanged" || ends.has(node.id);
    const below = [...node.children];
    while (!shows && below.length > 0) {
      const inner = expect(below.pop());
      below.push(...inner.children);
      const innerBox = expect(inner.box);
      shows =
        innerBox.status !== "unchanged" &&
        (["old", "new"] as const).some((side) => {
          const own =
            box.box === "both" || box.box === side ? box.item[side] : null;
          const its =
            innerBox.box === "both" || innerBox.box === side
              ? innerBox.item[side]
              : null;
          return (
            own !== null &&
            its !== null &&
            own.ranges.some(([start, end]) =>
              its.ranges.some(([from, to]) => from <= end && start <= to),
            )
          );
        });
    }
    node.parentCode = shows;
  }
  function index(node: BlockNode, chain: BlockNode[]): void {
    const rank = { directory: 0, file: 1, item: 1 };
    node.children.sort(
      (left, right) =>
        rank[left.kind] - rank[right.kind] ||
        (left.file ?? left).name.localeCompare((right.file ?? right).name),
    );
    for (const child of node.children) {
      child.chain = [...chain, child];
      nodes.set(child.id, child);
      index(child, child.chain);
      if (child.kind === "item") {
        const status = expect(child.box).status;
        if (status !== "unchanged") {
          for (const above of chain) {
            above.counts[status].add(expect(child.box).item.key);
          }
        }
      }
    }
    if (node.kind === "directory" && node !== root) {
      node.far = node.children.every((child) => child.far);
    }
    if (node.kind === "file") {
      const free = node.children.filter(
        (child) => child.box?.item.kind === "free-code",
      );
      assert(free.length <= 1, `${node.path} holds two free code boxes.`);
      node.freeCode = free[0] ?? null;
      assert(
        node.freeCode === null || node.freeCode.children.length === 0,
        `The free code of ${node.path} holds items.`,
      );
    }
  }
  index(root, []);

  const links: Link[] = changedRelations.map((relation) => ({
    source: expect(boxes.get(relationBoxId(relation.source, relation.status))),
    target: expect(boxes.get(relationBoxId(relation.target, relation.status))),
    kind: relation.kind,
    status: relation.status,
  }));
  // A relation hides inside every block holding both its ends, except the
  // one box that is both ends at once: that is a loop on a visible box.
  for (const link of links) {
    const source = expect(nodes.get(link.source.id)).chain;
    const target = expect(nodes.get(link.target.id)).chain;
    for (let at = 0; at < Math.min(source.length, target.length); at++) {
      const block = expect(source[at]);
      if (block !== target[at]) {
        break;
      }
      if (block.id !== link.source.id || block.id !== link.target.id) {
        block.inside += 1;
      }
    }
  }
  for (const box of boxes.values()) {
    if (box.box === "old") {
      links.push({
        source: box,
        target: expect(boxes.get(`new:${box.item.key}`)),
        kind: "move",
        status: "move",
      });
    }
  }
  return {
    root,
    nodes,
    links,
  };
}

/** `code` marks sem's "free-code" item and an open item's "parent code". */
export type KindIcon =
  | "function"
  | "type"
  | "heading"
  | "variable"
  | "code"
  | "file"
  | "directory";

// sem's item kinds are open strings; these are the ones it reports that an
// icon stands for. Any other kind is shown as its word after the name.
export const KIND_ICONS: ReadonlyMap<string, KindIcon> = new Map([
  ["function", "function"],
  ["method", "function"],
  ["constructor", "function"],
  ["getter", "function"],
  ["setter", "function"],
  ["type", "type"],
  ["class", "type"],
  ["interface", "type"],
  ["struct", "type"],
  ["enum", "type"],
  ["trait", "type"],
  ["heading", "heading"],
  ["variable", "variable"],
  ["constant", "variable"],
  ["property", "variable"],
  ["field", "variable"],
  ["free-code", "code"],
]);

export type Lead = {
  icon: KindIcon | null;
  word: string | null;
};

function itemLead(box: GraphBox): Lead {
  const icon = KIND_ICONS.get(box.item.kind) ?? null;
  return { icon, word: icon === null ? box.item.kind : null };
}

export function cornerOf(
  node: BlockNode,
): { item: BlockNode; label: string; top: boolean; lead: Lead } | null {
  if (node.freeCode !== null) {
    return {
      item: node.freeCode,
      label: node.freeCode.name,
      top: false,
      lead: itemLead(expect(node.freeCode.box)),
    };
  }
  return node.parentCode
    ? {
        item: node,
        label: "parent code",
        top: true,
        lead: { icon: "code", word: null },
      }
    : null;
}

// A block is one path, so a renamed File is two blocks and both show
// "renamed"; a path that is one File's old path and another's new path holds
// both Files.
function fileStatuses(
  node: BlockNode,
  files: readonly ManifestFile[],
  fileIndexes: SideFileIndexes,
): ("added" | "untracked" | "modified" | "renamed" | "removed")[] {
  if (node.kind !== "file" || node.far) {
    return [];
  }
  const indexes = [
    ...new Set(
      [fileIndexes.old.get(node.path), fileIndexes.new.get(node.path)].filter(
        (index) => index !== undefined,
      ),
    ),
  ];
  assert(
    indexes.length > 0,
    `Changed File ${node.path} is not in the manifest.`,
  );
  return indexes.map((index) => {
    const kind = expect(files[index], "A manifest File index names a File.")
      .entry.file_kind;
    if (kind.type === "untracked") {
      return "untracked";
    }
    switch (kind.status) {
      case "modified":
      case "added":
      case "renamed":
        return kind.status;
      case "deleted":
        return "removed";
      case "copied":
        throw new Error("Copies are never detected.");
    }
  });
}

export function fileStatus(
  node: BlockNode,
  files: readonly ManifestFile[],
  fileIndexes: SideFileIndexes,
): "added" | "modified" | "renamed" | "removed" | null {
  const statuses = new Set(fileStatuses(node, files, fileIndexes));
  if (statuses.size !== 1) {
    return null;
  }
  const status = expect([...statuses][0]);
  return status === "untracked" ? "added" : status;
}

export function blockLead(node: BlockNode): Lead {
  if (node.box !== null) {
    return itemLead(node.box);
  }
  return { icon: node.kind === "file" ? "file" : "directory", word: null };
}

export function countParts(
  node: BlockNode,
  collapsed: boolean,
  files: readonly ManifestFile[],
  fileIndexes: SideFileIndexes,
): [string, string][] {
  const signs: Record<CountedStatus, string> = {
    added: "+",
    modified: "~",
    removed: "−",
    renamed: "→",
    moved: "↗↘",
  };
  const parts: [string, string][] = COUNTED.filter(
    (status) => node.counts[status].size > 0,
  ).map((status) => [status, `${signs[status]}${node.counts[status].size}`]);
  if (
    !node.far &&
    node.kind !== "item" &&
    parts.length === 0 &&
    node.quiet === 0
  ) {
    parts.push(["note", "no changed items"]);
  }
  if (node.quiet > 0) {
    parts.push(["note", `○${node.quiet}`]);
  }
  if (collapsed && node.inside > 0) {
    parts.push(["note", `⇢${node.inside}`]);
  }
  const statuses = fileStatuses(node, files, fileIndexes);
  const mixed: [string, string][] =
    new Set(statuses).size > 1
      ? statuses.map((status) => [
          status === "untracked" ? "added" : status,
          status === "removed" ? "deleted" : status,
        ])
      : [];
  return [...mixed, ...parts];
}
