export type Cut = { from: number; to: number; card: string };
/** A box on screen, from the moment the voice reaches the phrase until the next mark. */
export type Mark = { x: number; y: number; width: number; height: number; phrase: string };
/** Lines of the file to highlight from the moment the voice reaches the phrase. */
export type Focus = { first: number; last: number; phrase: string };
/** `stillCard` is the card that replaces the longest wait in the take. The build finds the seconds. */
type Base = { id: string; narration: string; cuts: Cut[]; marks: Mark[]; stillCard?: string };
export type Scene =
  | (Base & { kind: 'terminal' | 'browser'; take: string })
  | (Base & { kind: 'concept'; drawing: string })
  | (Base & { kind: 'code'; sample: string; focus: Focus[] });
export type Script = { title: string; scenes: Scene[] };

const FIELD = /^-\s+([a-z]+):\s*(.*)$/;
const NUMBER = String.raw`(\d+(?:\.\d+)?)`;
const CUT = new RegExp(`^${NUMBER}-${NUMBER}\\s+(\\S.*)$`);
const STILL = /^still\s+(\S.*)$/;
const MARK = /^(\d+),(\d+),(\d+),(\d+) @ (\S.*)$/;
const FOCUS = /^(\d+)-(\d+) @ (\S.*)$/;
const SAMPLE = /^m[0-8]:\S+#L(\d+)-L(\d+)$/;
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
  if (!/^[a-z0-9-]+$/.test(id)) {
    throw new Error(`"${id}": a scene id has only a-z, 0-9 and "-"`);
  }
  const fields = new Map<string, string>();
  const cuts: Cut[] = [];
  const stillCards: string[] = [];
  const marks: Mark[] = [];
  const focus: string[] = [];
  const spoken: string[] = [];
  for (const line of lines.map((text) => text.trim()).filter((text) => text !== '')) {
    if (line.startsWith('#')) {
      throw new Error(`${id}: heading inside the scene: "${line}"`);
    }
    const [, name, value] = FIELD.exec(line) ?? [];
    const card = STILL.exec(value ?? '')?.[1];
    if (name === undefined || value === undefined) {
      if (line.startsWith('- ')) {
        throw new Error(`${id}: malformed field "${line}"`);
      }
      spoken.push(line);
    } else if (spoken.length > 0) {
      throw new Error(`${id}: field after the narration: "${line}"`);
    } else if (name === 'cut' && card !== undefined) {
      stillCards.push(card);
    } else if (name === 'cut') {
      cuts.push(parseCut(id, value));
    } else if (name === 'mark') {
      marks.push(parseMark(id, value));
    } else if (name === 'focus') {
      focus.push(value);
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
  const kind = fields.get('kind');
  const [stillCard, ...more] = stillCards;
  if (more.length > 0) {
    throw new Error(`${id}: more than one "cut: still"`);
  }
  if ((kind === 'concept' || kind === 'code') && (cuts.length > 0 || stillCard !== undefined)) {
    throw new Error(`${id}: ${kind} scene cannot have "cut"`);
  }
  const base = { id, narration: spoken.join(' '), cuts, marks, ...(stillCard === undefined ? {} : { stillCard }) };
  if (focus.length > 0 && kind !== 'code') {
    throw new Error(`${id}: ${kind ?? 'unknown'} scene cannot have "focus"`);
  }
  switch (kind) {
    case 'terminal':
    case 'browser':
      return { ...base, kind, take: source(id, kind, fields, 'take') };
    case 'concept':
      return { ...base, kind, drawing: source(id, kind, fields, 'drawing') };
    case 'code': {
      const sample = source(id, kind, fields, 'sample');
      const [, first, last] = SAMPLE.exec(sample) ?? [];
      if (first === undefined || last === undefined) {
        throw new Error(`${id}: malformed sample "${sample}"`);
      }
      return { ...base, kind, sample, focus: focus.map((value) => parseFocus(id, value, Number(first), Number(last))) };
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
  if (Number(to) <= Number(from)) {
    throw new Error(`${id}: cut ends before it starts`);
  }
  return { from: Number(from), to: Number(to), card };
}

function parseMark(id: string, value: string): Mark {
  const [, x, y, width, height, phrase] = MARK.exec(value) ?? [];
  if (phrase === undefined) {
    throw new Error(`${id}: malformed mark "${value}"`);
  }
  return { x: Number(x), y: Number(y), width: Number(width), height: Number(height), phrase };
}

function parseFocus(id: string, value: string, start: number, end: number): Focus {
  const [, first, last, phrase] = FOCUS.exec(value) ?? [];
  if (first === undefined || last === undefined || phrase === undefined) {
    throw new Error(`${id}: malformed focus "${value}"`);
  }
  const focus = { first: Number(first), last: Number(last), phrase };
  if (focus.first < start || focus.last > end || focus.last < focus.first) {
    throw new Error(`${id}: focus ${first}-${last} is outside the sample`);
  }
  return focus;
}
