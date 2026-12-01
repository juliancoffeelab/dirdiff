import { createContext, useContext } from "solid-js";
import { expect } from "../utils";

export type DiffViewMode = "split" | "inline";

/**
 * Code below the ChangeSet branch that renders diffs takes `DiffViewMode`.
 * Review renders none and takes only where History sits, which every view has.
 */
export type HudView = DiffViewMode | "structure";

export const HudViewContext = createContext<() => HudView>();

export function useHudView(): () => HudView {
  return expect(useContext(HudViewContext), "HudView is provided by App.");
}
