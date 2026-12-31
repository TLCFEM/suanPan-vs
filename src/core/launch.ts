import * as path from 'path';

export interface ContainerOptions {
    runtime: string;
    image: string;
    cpus: number;
}

export function buildLaunch(
    model: string, directory: string, executable: string, flags: string[], container?: ContainerOptions
) {
    const cwd = path.resolve(path.dirname(model), directory);
    if (!container) return { executable, args: [...flags, '-f', model], cwd };

    const relative = path.relative(cwd, model);
    if (path.isAbsolute(relative) || relative === '..' || relative.startsWith('..' + path.sep)) {
        throw new Error('The model must be inside the container working directory (suanpan.directory).');
    }
    const image = container.image.trim();
    if (!image || image.startsWith('-') || /\s/.test(image)) {
        throw new Error('Set suanpan.image to a single container image name.');
    }
    return {
        executable: container.runtime,
        args: [
            'run', '--rm', `--cpus=${container.cpus}`, '-v', `${cwd}:/dirty`, '-w', '/dirty',
            image, 'sp', ...flags, '-f', '/dirty/' + relative.split(path.sep).join('/'),
        ],
        cwd,
    };
}
