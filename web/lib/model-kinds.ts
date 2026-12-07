import type { ServiceName } from "./model-catalog-types";

/** A model a provider listed, with what it is for when the provider said so. */
export type ListedModel = { id: string; kinds?: string[] };

// Names of models that are not for chat: speech, transcription, images,
// video, live audio, moderation. Matched as whole words of the model ID.
const NOT_CHAT = new Set([
  "tts",
  "whisper",
  "transcribe",
  "speech",
  "audio",
  "realtime",
  "live",
  "dall",
  "image",
  "imagen",
  "veo",
  "sora",
  "lyria",
  "moderation",
]);
// Embedding families whose IDs do not say "embed".
const EMBEDDING_FAMILIES = new Set(["bge", "e5", "gte"]);

function words(id: string): string[] {
  return id.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
}

function looksLikeEmbedding(id: string): boolean {
  return words(id).some(
    (word) => word.startsWith("embed") || EMBEDDING_FAMILIES.has(word),
  );
}

/**
 * Whether a listed model can serve this model type. The provider's own word
 * decides when it gave one; otherwise the model ID is read, which can miss a
 * model with an unusual name — the field still takes any ID typed by hand.
 */
export function fitsModelType(model: ListedModel, service: ServiceName): boolean {
  if (service === "search") return false;
  const kind = service === "embedding" ? "embedding" : "llm";
  if (kind === "embedding") {
    return model.kinds ? model.kinds.includes("embedding") : looksLikeEmbedding(model.id);
  }
  // A speech or image model can be listed as generating text; its name still
  // says it is not for chat.
  if (words(model.id).some((word) => NOT_CHAT.has(word))) return false;
  return model.kinds ? model.kinds.includes("llm") : !looksLikeEmbedding(model.id);
}
