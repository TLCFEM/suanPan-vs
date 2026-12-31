import { argumentAt, CommandDatabase } from './database';
import { ParsedDocument, Statement, SourceToken } from './parser';

export interface SymbolInfo {
    category: string;
    tag: number;
    typeName?: string;
    statement: Statement;
    token: SourceToken;
}

export interface Model {
    parsed: ParsedDocument;
    symbols: Map<string, Map<number, SymbolInfo>>;
    /** All definitions in document order. */
    definitions: SymbolInfo[];
    variables: Map<string, { name: string; statement: Statement; token: SourceToken }>;
    domains: Statement[];
    /** Computed only when reference diagnostics or navigation request a full scan. */
    readonly references: readonly Reference[];
}

export interface Reference {
    category: string;
    tag: number;
    token: SourceToken;
}

const OBJECT_TYPES = new Set([
    'node', 'element', 'material', 'section', 'constraint', 'load', 'amplitude', 'expression',
    'group', 'step', 'solver', 'integrator', 'converger', 'criterion', 'recorder', 'modifier', 'interaction',
]);

const OBJECT_COMMANDS = new Set(['peek', 'delete', 'erase', 'remove', 'enable', 'disable', 'mute', 'protect', 'suspend']);

/** Group generators take an extra `nodegroup`/`elementgroup` token before the tag. */
const GROUP_GENERATOR_COMMANDS = new Set(['generate', 'generatebyrule', 'generatebypoint', 'generatebyplane']);

function integerValue(token: SourceToken | undefined): number | undefined {
    if (!token || !/^\d+$/.test(token.value)) return undefined;
    const value = Number(token.value);
    return Number.isSafeInteger(value) ? value : undefined;
}

/** Find the token index that holds the object tag, if the statement defines one. */
export function tagTokenIndex(statement: Statement, database: CommandDatabase): number | undefined {
    const command = database.findCommand(statement.verb);
    if (!command) return undefined;

    if (['node', 'domain', 'mass', 'recorder', 'hdf5recorder', 'plainrecorder'].includes(statement.verb)) {
        return 1;
    }

    if (command.category && database.isTypedCategory(command.category)) {
        const numeric = (index: number) => !!statement.tokens[index] && /^\d+$/.test(statement.tokens[index].value);
        // Shorthand commands (`fix`, `cload`, `nodegroup`, ...) use their own
        // name in place of the type keyword, so the tag follows immediately.
        if (command.name !== command.category) {
            return GROUP_GENERATOR_COMMANDS.has(command.name) ? 2 : 1;
        }
        if (!command.types?.length) return undefined;
        // `group generate nodegroup 4 ...` names the generator first and the
        // generated object type second, so the tag is the third token.
        if (
            command.category === 'group' &&
            GROUP_GENERATOR_COMMANDS.has(statement.tokens[1]?.value.toLowerCase() ?? '')
        ) {
            return 3;
        }
        // `section NZ2D 1000WB215 5 ...` inserts a designation before the tag.
        if (command.category === 'section') {
            if (numeric(2)) return 2;
            return numeric(3) ? 3 : undefined;
        }
        return numeric(2) ? 2 : undefined;
    }

    return undefined;
}

export function buildModel(parsed: ParsedDocument, database: CommandDatabase): Model {
    const symbols = new Map<string, Map<number, SymbolInfo>>();
    const definitions: SymbolInfo[] = [];
    const variables = new Map<string, { name: string; statement: Statement; token: SourceToken }>();
    const domains: Statement[] = [];

    const add = (symbol: SymbolInfo) => {
        const bucket = symbols.get(symbol.category) ?? new Map<number, SymbolInfo>();
        // First definition wins, matching the interpreter where duplicate tags
        // are rejected but the original object remains accessible.
        if (!bucket.has(symbol.tag)) bucket.set(symbol.tag, symbol);
        symbols.set(symbol.category, bucket);
        definitions.push(symbol);
    };

    for (const statement of parsed.statements) {
        if (statement.verb === 'domain') domains.push(statement);

        if (statement.verb === 'var' || statement.verb === 'variable') {
            const name = statement.tokens[1];
            if (name) {
                variables.set(name.value.toLowerCase(), { name: name.value, statement, token: name });
            }
            continue;
        }

        const command = database.findCommand(statement.verb);
        if (!command?.category) continue;

        const tagIndex = tagTokenIndex(statement, database);
        if (tagIndex === undefined) continue;

        const token = statement.tokens[tagIndex];
        const tag = integerValue(token);
        if (tag === undefined || !token) continue;

        const typeIndex = database.typeTokenIndex(statement.verb);
        let typeName = typeIndex === undefined ? undefined : statement.tokens[typeIndex]?.value;
        if (
            typeName === undefined &&
            command.category &&
            database.isTypedCategory(command.category) &&
            command.name !== command.category
        ) {
            // Shorthand commands (`fix`, `cload`, `nodegroup`) name the type
            // themselves; generators take it from the following token.
            typeName = GROUP_GENERATOR_COMMANDS.has(command.name)
                ? statement.tokens[1]?.value
                : database.findType(command.category, command.name)?.name ?? command.name;
        }

        add({ category: command.category, tag, typeName, statement, token });
    }

    let references: Reference[] | undefined;
    return {
        parsed, symbols, definitions, variables, domains,
        get references() {
            return references ??= parsed.statements.flatMap(statement => referencesIn(statement, database));
        },
    };
}

export function findSymbol(model: Model, category: string, tag: number): SymbolInfo | undefined {
    return model.symbols.get(category)?.get(tag);
}

/** Definitions of a category, sorted by tag. */
export function symbolsOf(model: Model, category: string): SymbolInfo[] {
    return [...(model.symbols.get(category)?.values() ?? [])].sort((a, b) => a.tag - b.tag);
}

const REFERENCE_PATTERNS: Array<[RegExp, string]> = [
    [/\bmaterial tag\b/, 'material'],
    [/\bsection tag\b/, 'section'],
    [/\bamplitude tag\b/, 'amplitude'],
    // `node group tags` / `element group tags` refer to group objects.
    [/\bgroup tags?\b|\bgroups?\b/, 'group'],
    [/\bstep tag\b/, 'step'],
    [/\bsolver tag\b/, 'solver'],
    [/\bintegrator tag\b/, 'integrator'],
    [/\bconverger tag\b/, 'converger'],
    [/\bcriterion tag\b/, 'criterion'],
    [/\bnode i\b|\bnode j\b|\bnode tag\b|\bnodes?\b/, 'node'],
    [/\belement tags?\b|\bhost element tag\b|\belements? to be\b|\belements?\/nodes?\b/, 'element'],
];

/** Resolve all integer arguments with one snippet alignment per statement. */
function referencesIn(statement: Statement, database: CommandDatabase, only?: number): Reference[] {
    const { verb, tokens } = statement;
    const management = OBJECT_COMMANDS.has(verb);
    const target = management ? tokens[1]?.value.toLowerCase() : undefined;
    if (management && (!target || !OBJECT_TYPES.has(target))) return [];
    const snippet = management ? undefined : database.snippetFor(verb, tokens.map(token => token.value));
    const references: Reference[] = [];
    const definition = tagTokenIndex(statement, database);
    const start = management ? 2 : 1;
    const end = only === undefined ? tokens.length : Math.min(tokens.length, only + 1);
    for (let index = Math.max(start, only ?? start); index < end; index++) {
        if (index === definition) continue;
        const token = tokens[index];
        const tag = integerValue(token);
        if (tag === undefined) continue;
        const description = argumentAt(snippet, index)?.description.toLowerCase();
        const category = target ?? (description && REFERENCE_PATTERNS.find(([pattern]) => pattern.test(description))?.[1]);
        if (category) references.push({ category, tag, token });
    }
    return references;
}

/** Resolve one statement without forcing a document-wide reference scan. */
export function referenceAt(
    statement: Statement,
    index: number,
    database: CommandDatabase
): Reference | undefined {
    if (integerValue(statement.tokens[index]) === undefined) return undefined;
    return referencesIn(statement, database, index)[0];
}
