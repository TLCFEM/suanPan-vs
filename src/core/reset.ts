/** Accepted spellings in Toolbox/command.cpp::reset_handler. */
const targets: Record<string, string[]> = {
    model: ['model'],
    warnings: ['warning', 'warnings'],
    errors: ['error', 'errors'],
};

export function resetTarget(value: string): string | undefined {
    return Object.keys(targets).find(key => targets[key].includes(value.toLowerCase()));
}

export function remainingTargets(values: string[]): string[] {
    const used = new Set(values.map(resetTarget));
    return Object.keys(targets).filter(key => !used.has(key));
}
