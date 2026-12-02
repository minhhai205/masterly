import type { KnowledgeType, ModuleEdit, PathMap } from "./api";

/** Rows an outline may hold, as the server allows. */
export const MAX_MODULES = 20;
export const MAX_POINTS = 7;

export interface DraftPoint {
  /** Stable while editing; the saved id when there is one. */
  key: string;
  id?: string;
  name: string;
  type: KnowledgeType;
  prerequisite_ids: string[];
  topic_source_ids: string[];
}

export interface DraftModule {
  key: string;
  id?: string;
  name: string;
  objective: string;
  points: DraftPoint[];
}

export type DraftIssue =
  | { code: "no_modules" }
  | { code: "blank_module"; module: number }
  | { code: "no_points"; module: number }
  | { code: "blank_point"; module: number; point: number };

let count = 0;
export const draftKey = () => `draft_${(count += 1)}`;

export function draftFromMap(map: PathMap): DraftModule[] {
  return map.modules.map((module) => ({
    key: module.id,
    id: module.id,
    name: module.name,
    objective: module.objective,
    points: module.knowledge_points.map((point) => ({
      key: point.id,
      id: point.id,
      name: point.name,
      type: point.type,
      prerequisite_ids: point.prerequisite_ids,
      topic_source_ids: point.topic_source_ids,
    })),
  }));
}

export function move<T>(items: T[], from: number, to: number): T[] {
  if (from === to || to < 0 || to >= items.length) return items;
  const next = [...items];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
}

export function draftIssues(modules: DraftModule[]): DraftIssue[] {
  if (modules.length === 0) return [{ code: "no_modules" }];
  const issues: DraftIssue[] = [];
  modules.forEach((module, index) => {
    if (!module.name.trim()) issues.push({ code: "blank_module", module: index });
    if (module.points.length === 0) issues.push({ code: "no_points", module: index });
    module.points.forEach((point, pointIndex) => {
      if (point.name.trim().length < 2) {
        issues.push({ code: "blank_point", module: index, point: pointIndex });
      }
    });
  });
  return issues;
}

/**
 * What the server is sent. A point removed here is also dropped from the
 * prerequisites of the others: removing it is the learner's answer to them.
 */
export function draftPayload(modules: DraftModule[]): ModuleEdit[] {
  const kept = new Set(
    modules.flatMap((module) => module.points.flatMap((point) => (point.id ? [point.id] : []))),
  );
  return modules.map((module) => ({
    id: module.id,
    name: module.name.trim(),
    objective: module.objective.trim(),
    knowledge_points: module.points.map((point) => ({
      id: point.id,
      name: point.name.trim(),
      type: point.type,
      prerequisite_ids: point.prerequisite_ids.filter((id) => kept.has(id)),
      topic_source_ids: point.topic_source_ids,
    })),
  }));
}
