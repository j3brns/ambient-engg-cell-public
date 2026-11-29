const basicCatalog =
  "https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json";

export function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function label(value: unknown): value is string {
  return (
    typeof value === "string" && value.trim().length > 0 && value.length <= 120
  );
}

// shortcut: this fixture renderer supports one clarification surface. Expand the catalogue only after the handover contract is approved.
export function readSurfaceComponents(
  payload: unknown,
  surfaceId: string,
  count: number
) {
  if (import.meta.env.VITE_A2UI_PROTOTYPE !== "1") return;

  if (typeof payload !== "string" || payload.length > 4096) return;
  let messages: unknown;
  try {
    messages = JSON.parse(payload);
  } catch {
    return;
  }
  if (!Array.isArray(messages) || messages.length !== 2) return;

  const create = record(record(messages[0]).createSurface);
  const update = record(record(messages[1]).updateComponents);
  if (
    record(messages[0]).version !== "v0.9.1" ||
    record(messages[1]).version !== "v0.9.1" ||
    create.catalogId !== basicCatalog ||
    create.sendDataModel !== false ||
    create.surfaceId !== surfaceId ||
    update.surfaceId !== create.surfaceId ||
    !Array.isArray(update.components) ||
    update.components.length !== count
  )
    return;

  return update.components.map(record);
}

export function readClarificationSurface(payload: unknown) {
  const components = readSurfaceComponents(payload, "clarification", 4);
  if (!components) return;
  const [root, field, button, caption] = components;
  const event = record(record(button.action).event);
  if (
    root.id !== "root" ||
    root.component !== "Column" ||
    !Array.isArray(root.children) ||
    root.children.length !== 2 ||
    root.children[0] !== "response" ||
    root.children[1] !== "submit" ||
    field.id !== "response" ||
    field.component !== "TextField" ||
    field.variant !== "longText" ||
    record(field.value).path !== "/response" ||
    button.id !== "submit" ||
    button.component !== "Button" ||
    button.child !== "caption" ||
    event.name !== "submitClarification" ||
    record(record(event.context).response).path !== "/response" ||
    caption.id !== "caption" ||
    caption.component !== "Text" ||
    !label(field.label) ||
    !label(caption.text)
  )
    return;

  return { fieldLabel: field.label, submitLabel: caption.text };
}
