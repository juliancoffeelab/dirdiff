import { Show, type JSX, type ParentProps } from "solid-js";
import { SlidersHorizontal } from "lucide-solid";

type OptionsPopoverProps = ParentProps<{
  name: string;
  subtitle: string;
  triggerLabel: string;
  tooltip: string;
  badgeLabel: string | null;
  registerToggle: ((toggle: () => void) => void) | null;
}>;

/**
 * Places a `position: fixed` popover just under its trigger's left edge, from
 * its `beforetoggle` on opening. It is placed once: while it is open, a page
 * scroll or resize that moves the trigger closes it, so it never stays behind
 * detached from the trigger.
 */
export function placeUnder(trigger: HTMLElement, popover: HTMLElement): void {
  const at = trigger.getBoundingClientRect();
  popover.style.top = `${at.bottom + 4}px`;
  popover.style.left = `${at.left}px`;
  const open = new AbortController();
  const closeIfMoved = (): void => {
    const now = trigger.getBoundingClientRect();
    if (now.left !== at.left || now.bottom !== at.bottom) {
      popover.hidePopover();
    }
  };
  window.addEventListener("scroll", closeIfMoved, {
    passive: true,
    signal: open.signal,
  });
  window.addEventListener("resize", closeIfMoved, { signal: open.signal });
  popover.addEventListener(
    "toggle",
    (event) => {
      if (event.newState === "closed") {
        open.abort();
      }
    },
    { signal: open.signal },
  );
}

export function OptionsPopover(props: OptionsPopoverProps): JSX.Element {
  let trigger!: HTMLButtonElement;
  let popover!: HTMLDivElement;

  function toggle(): void {
    popover.togglePopover();
  }
  props.registerToggle?.(toggle);

  return (
    <div class="ui-options-menu">
      <button
        ref={trigger}
        type="button"
        class="ui-options-trigger"
        aria-label={props.triggerLabel}
        title={props.tooltip}
        onClick={toggle}
      >
        <SlidersHorizontal class="ui-options-trigger-icon" aria-hidden="true" />
        <Show when={props.badgeLabel} keyed>
          {(label) => <span class="ui-options-badge" aria-label={label} />}
        </Show>
      </button>
      <div
        ref={popover}
        popover="auto"
        class="ui-options-popover"
        role="region"
        aria-label={`${props.name} options`}
        on:beforetoggle={(event: ToggleEvent) => {
          if (event.newState === "open") {
            placeUnder(trigger, popover);
          }
        }}
      >
        <div class="ui-options-popover-header">
          <SlidersHorizontal
            class="ui-options-popover-icon"
            aria-hidden="true"
          />
          <div class="ui-options-popover-copy">
            <strong>{props.name}</strong>
            <span>{props.subtitle}</span>
          </div>
        </div>
        <div class="ui-options-popover-divider" />
        {props.children}
      </div>
    </div>
  );
}
