// Shell compatibility only. The original Octane inputs are not edited.
import * as std from 'std';
import * as os from 'os';

globalThis.performance = { now: os.now };
globalThis.load = function (filename) {
    std.loadScript(filename);
};
globalThis.read = function (filename) {
    const contents = std.loadFile(filename);
    if (contents === null) throw new Error('Cannot read ' + filename);
    return contents;
};

std.loadScript('run.js');
if (globalThis.success !== true) {
    throw new Error('Octane reported an error; this run has no valid aggregate score');
}
