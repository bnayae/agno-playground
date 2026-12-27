export type Cut = { from: number; to: number; card: string };
export type Mark = { x: number; y: number; width: number; height: number; from: number; to: number };
type Base = { id: string; narration: string; cuts: Cut[]; marks: Mark[] };
export type Scene =
  | (Base & { kind: 'terminal' | 'browser'; take: string })
  | (Base & { kind: 'concept'; drawing: string })
  | (Base & { kind: 'code'; sample: string });
export type Script = { title: string; scenes: Scene[] };

const FIELD = /^-\s+([a-z]+):\s*(.*)$/;
const NUMBER = String.raw`(\d+(?:\.\d+)?)`;
const CUT = new RegExp(`^${NUMBER}-${NUMBER}\\s+(\\S.*)$`);
const MARK = new RegExp(`^(\\d+),(\\d+),(\\d+),(\\d+) @ ${NUMBER}-${NUMBER}$`);
const SAMPLE = /^m[0-8]:\S+#L\d+-L\d+$/;
/** The field that names what each kind of scene shows. */
const SOURCES = ['take', 'drawing', 'sample'];

/** Reads a `script.md`. Every error message starts with the id of the scene it is about. */
export function parseScript(markdown: string): Script {
  const [head = '', ...blocks] = markdown.split(/^## /m);
  const title = /^# (.+)$/m.exec(head)?.[1]?.trim();
  if (title === undefined) {
    throw new Error('script: no title');
  }
  if (blocks.length === 0) {
    throw new Error('script: no scenes');
  }
  const scenes = blocks.map(parseScene);
  const seen = new Set<string>();
  for (const { id } of scenes) {
    if (seen.has(id)) {
      throw new Error(`${id}: id appears twice`);
    }
    seen.add(id);
  }
  return { title, scenes };
}

function parseScene(block: string): Scene {
  const [heading = '', ...lines] = block.split(/\r?\n/);
  const id = heading.trim();
  const fields = new Map<string, string>();
  const cuts: Cut[] = [];
  const marks: Mark[] = [];
  const spoken: string[] = [];
  for (const line of lines.map((text) => text.trim()).filter((text) => text !== '')) {
    const [, name, value] = FIELD.exec(line) ?? [];
    if (name === undefined || value === undefined) {
      spoken.push(line);
    } else if (spoken.length > 0) {
      throw new Error(`${id}: field after the narration: "${line}"`);
    } else if (name === 'cut') {
      cuts.push(parseCut(id, value));
    } else if (name === 'mark') {
      marks.push(parseMark(id, value));
    } else if (name !== 'kind' && !SOURCES.includes(name)) {
      throw new Error(`${id}: unknown field "${name}"`);
    } else if (fields.has(name)) {
      throw new Error(`${id}: field "${name}" appears twice`);
    } else {
      fields.set(name, value);
    }
  }
  if (spoken.length === 0) {
    throw new Error(`${id}: no narration`);
  }
  const base = { id, narration: spoken.join(' '), cuts, marks };
  const kind = fields.get('kind');
  switch (kind) {
    case 'terminal':
    case 'browser':
      return { ...base, kind, take: source(id, kind, fields, 'take') };
    case 'concept':
      return { ...base, kind, drawing: source(id, kind, fields, 'drawing') };
    case 'code': {
      const sample = source(id, kind, fields, 'sample');
      if (!SAMPLE.test(sample)) {
        throw new Error(`${id}: malformed sample "${sample}"`);
      }
      return { ...base, kind, sample };
    }
    default:
      throw new Error(`${id}: unknown kind "${kind ?? ''}"`);
  }
}

/** The value of the one source field that this kind needs. Another kind's field is an error. */
function source(id: string, kind: string, fields: ReadonlyMap<string, string>, wanted: string): string {
  const extra = SOURCES.find((name) => name !== wanted && fields.has(name));
  if (extra !== undefined) {
    throw new Error(`${id}: ${kind} scene cannot have "${extra}"`);
  }
  const value = fields.get(wanted);
  if (value === undefined || value === '') {
    throw new Error(`${id}: ${kind} scene needs "${wanted}"`);
  }
  return value;
}

function parseCut(id: string, value: string): Cut {
  const [, from, to, card] = CUT.exec(value) ?? [];
  if (from === undefined || to === undefined || card === undefined) {
    throw new Error(`${id}: malformed cut "${value}"`);
  }
  return { ...range(id, 'cut', from, to), card };
}

function parseMark(id: string, value: string): Mark {
  const [, x, y, width, height, from, to] = MARK.exec(value) ?? [];
  if (from === undefined || to === undefined) {
    throw new Error(`${id}: malformed mark "${value}"`);
  }
  return { x: Number(x), y: Number(y), width: Number(width), height: Number(height), ...range(id, 'mark', from, to) };
}

function range(id: string, name: string, from: string, to: string): { from: number; to: number } {
  if (Number(to) <= Number(from)) {
    throw new Error(`${id}: ${name} ends before it starts`);
  }
  return { from: Number(from), to: Number(to) };
}
