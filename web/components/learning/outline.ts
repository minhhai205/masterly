import type { ArrangedPart, PathConcept, PathPart } from "@/features/learning/api";

/** The outline as sent to be saved. */
export function arranged(parts: PathPart[]): ArrangedPart[] {
  return parts.map((part) => ({
    id: part.id,
    name: part.name,
    objective: part.objective,
    concepts: part.concepts.map((concept) => concept.id),
  }));
}

/** *id* taken from where it is and put into part *to* at *place* (counted before it is taken). */
export function moveConcept(parts: ArrangedPart[], id: string, to: number, place: number): ArrangedPart[] {
  const from = parts.findIndex((part) => part.concepts.includes(id));
  if (from < 0) return parts;
  const at = parts[from].concepts.indexOf(id);
  const next = parts.map((part) => ({ ...part, concepts: part.concepts.filter((item) => item !== id) }));
  next[to].concepts.splice(from === to && at < place ? place - 1 : place, 0, id);
  return next;
}

/** One place up or down; past the end of a part, into the one next to it. */
export function stepConcept(parts: ArrangedPart[], id: string, step: 1 | -1): ArrangedPart[] {
  const part = parts.findIndex((item) => item.concepts.includes(id));
  const at = parts[part].concepts.indexOf(id);
  if (step === -1) {
    if (at > 0) return moveConcept(parts, id, part, at - 1);
    return part > 0 ? moveConcept(parts, id, part - 1, parts[part - 1].concepts.length) : parts;
  }
  if (at < parts[part].concepts.length - 1) return moveConcept(parts, id, part, at + 2);
  return part < parts.length - 1 ? moveConcept(parts, id, part + 1, 0) : parts;
}

/** A new part called *name* from concept *id* on. */
export function splitPart(parts: ArrangedPart[], id: string, name: string): ArrangedPart[] {
  return parts.flatMap((part) => {
    const at = part.concepts.indexOf(id);
    if (at <= 0) return [part];
    return [
      { ...part, concepts: part.concepts.slice(0, at) },
      { id: null, name, objective: "", concepts: part.concepts.slice(at) },
    ];
  });
}

/** Part *index* joined to the one before it, which keeps its name. */
export function joinPart(parts: ArrangedPart[], index: number): ArrangedPart[] {
  const joined = { ...parts[index - 1], concepts: [...parts[index - 1].concepts, ...parts[index].concepts] };
  return [...parts.slice(0, index - 1), joined, ...parts.slice(index + 1)];
}

export function stepPart(parts: ArrangedPart[], index: number, step: 1 | -1): ArrangedPart[] {
  const next = [...parts];
  [next[index], next[index + step]] = [next[index + step], next[index]];
  return next;
}

export function leaveOut(parts: ArrangedPart[], ids: string[]): ArrangedPart[] {
  return parts.map((part) => ({ ...part, concepts: part.concepts.filter((id) => !ids.includes(id)) }));
}

/** What the outline's relations mean for each concept as it is arranged now. */
export interface ConceptNotes {
  /** It comes this early because these need it. */
  first: { name: string; reason: string }[];
  /** It needs these, but they come after it. */
  late: { id: string; name: string }[];
}

export function conceptNotes(parts: PathPart[]): Map<string, ConceptNotes> {
  const concepts: PathConcept[] = parts.flatMap((part) => part.concepts);
  const place = new Map(concepts.map((concept, index) => [concept.id, index]));
  const notes = new Map<string, ConceptNotes>(concepts.map((concept) => [concept.id, { first: [], late: [] }]));
  for (const concept of concepts) {
    for (const need of concept.requires) {
      const inOrder = (place.get(need.id) ?? -1) < (place.get(concept.id) ?? 0);
      if (!inOrder) notes.get(concept.id)?.late.push({ id: need.id, name: need.name });
      else if (need.moved_up) notes.get(need.id)?.first.push({ name: concept.name, reason: need.reason });
    }
  }
  return notes;
}
