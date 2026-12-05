import { Show, type JSX } from "solid-js";
import { assert } from "../utils";

type TextareaEvent<E extends Event> = E & {
  currentTarget: HTMLTextAreaElement;
};

export type TextComposerProps = {
  class: string;
  label: string;
  placeholder: string;
  submitLabel: string;
  discardLabel: string;
  value: string;
  // The persisted draft the text belongs to, null before one exists.
  draftId: string | null;
  // Disables the text and submission; Discard stays usable.
  disabled: boolean;
  submittable: boolean;
  submitting: boolean;
  discardable: boolean;
  // Returns false when the change is refused; the text reverts to `value`.
  onChange(value: string): boolean;
  onSubmit(): Promise<boolean>;
  onDiscard(): boolean;
  // Uploads pasted or dropped files and returns the text that refers to them.
  uploadFiles(files: readonly File[]): Promise<string | null>;
};

export function TextComposer(props: TextComposerProps): JSX.Element {
  // An upload finishes after the user may have typed, so its text goes in at
  // the selection as it stands then, and reaches the draft through the
  // textarea's own input handler, the one path that changes the text. It goes
  // in only while the draft the paste went into is still there, and only
  // until this composer submits or discards: a textarea that outlives its
  // draft (a reply's) would otherwise recreate a draft begun after the paste.
  let generation = 0;
  function insertFiles(
    event: TextareaEvent<ClipboardEvent | DragEvent>,
    files: FileList | undefined,
  ): void {
    if (files === undefined || files.length === 0) {
      return;
    }
    event.preventDefault();
    const textarea = event.currentTarget;
    // Pasting with no draft yet starts one when the text goes in, so only a
    // draft that existed at the paste is required to remain.
    const pastedInto = props.draftId;
    const pastedGeneration = generation;
    // A throw here reaches the unhandled-rejection Toast.
    void props.uploadFiles([...files]).then((text) => {
      if (text === null) {
        return;
      }
      if (
        !textarea.isConnected ||
        textarea.disabled ||
        generation !== pastedGeneration ||
        (pastedInto !== null && props.draftId !== pastedInto)
      ) {
        throw new Error(
          `The input was closed or discarded during the upload. Paste this where it belongs: ${text}`,
        );
      }
      textarea.setRangeText(
        text,
        textarea.selectionStart,
        textarea.selectionEnd,
        "end",
      );
      textarea.dispatchEvent(new Event("input", { bubbles: true }));
    });
  }
  const blank = () => props.value.trim().length === 0;
  return (
    <form
      class={`ui-composer ${props.class}`}
      onSubmit={(event) => {
        event.preventDefault();
        if (
          props.disabled ||
          !props.submittable ||
          props.submitting ||
          blank()
        ) {
          return;
        }
        void props.onSubmit().then((submitted) => {
          if (submitted) {
            generation += 1;
          }
        });
      }}
    >
      {/* The textarea and a hidden copy of its text share one grid cell, so
          the cell, and with it the textarea, grows with the text without
          measuring it. The trailing space keeps a final empty line. */}
      <div class="ui-composer-field" data-text={`${props.value} `}>
        <textarea
          aria-label={props.label}
          placeholder={props.placeholder}
          rows="1"
          value={props.value}
          disabled={props.disabled || props.submitting}
          onInput={(event) => {
            if (!props.onChange(event.currentTarget.value)) {
              event.currentTarget.value = props.value;
            }
          }}
          onPaste={(event) => insertFiles(event, event.clipboardData?.files)}
          onDragOver={(event) => {
            // Without this the browser does not deliver a file drop to the
            // textarea and opens the file instead.
            if (event.dataTransfer?.types.includes("Files") === true) {
              event.preventDefault();
            }
          }}
          onDrop={(event) => insertFiles(event, event.dataTransfer?.files)}
          onKeyDown={(event) => {
            if (
              event.key === "Enter" &&
              (event.metaKey || event.ctrlKey) &&
              !event.shiftKey &&
              !event.altKey
            ) {
              event.preventDefault();
              const form = event.currentTarget.form;
              assert(form !== null, "A composer textarea requires its form.");
              form.requestSubmit();
            }
          }}
        />
      </div>
      <div class="ui-composer-actions">
        <Show when={props.discardable}>
          <button
            type="button"
            class="ui-composer-secondary"
            disabled={props.submitting}
            onClick={() => {
              if (props.onDiscard()) {
                generation += 1;
              }
            }}
          >
            {props.discardLabel}
          </button>
        </Show>
        <button
          type="submit"
          class="ui-composer-primary"
          disabled={
            props.disabled || !props.submittable || props.submitting || blank()
          }
        >
          {props.submitting ? "Submitting…" : props.submitLabel}
        </button>
      </div>
    </form>
  );
}
