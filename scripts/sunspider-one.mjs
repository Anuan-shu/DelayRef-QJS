// One upstream input per fresh process. Read before timing; compile + execute timed.
import * as std from 'std';
import * as os from 'os';

const filename = scriptArgs[1];
if (!filename) throw new Error('Expected a SunSpider input path');
const source = std.loadFile(filename);
if (source === null) throw new Error('Cannot read ' + filename);
const start = os.now();
let upstreamError = null;
try { std.evalScript(source); }
catch (error) { upstreamError = error; }
const elapsed = os.now() - start;
if (!Number.isFinite(elapsed) || elapsed < 0) throw new Error('Invalid timer result');
let validation = {upstream: 'passed'};
if (filename.replace(/\\/g, '/').endsWith('/3d-raytrace.js')) {
    // Validate all pixels independently, outside timing. The upstream decimal
    // string-length assertion is sensitive to tiny libm rounding differences.
    const ref = JSON.parse(std.loadFile('benchmarks/SunSpider/raytrace-v8-reference.json'));
    const marker = 'var pixels = ';
    const begin = globalThis.testOutput.indexOf(marker) + marker.length;
    const end = globalThis.testOutput.indexOf(';', begin);
    const actual = JSON.parse(globalThis.testOutput.slice(begin, end).replace(/,\s*]/g, ']'));
    if (ref.upstream_error !== null || actual.length !== 30) throw new Error('Invalid raytrace reference/output');
    let maxError = 0;
    for (let y=0; y<30; y++) {
        if (actual[y].length !== 30) throw new Error('Invalid raytrace output row');
        for (let x=0; x<30; x++) {
            if (actual[y][x].length !== 3) throw new Error('Invalid raytrace pixel');
            for (let c=0; c<3; c++) {
                const value = actual[y][x][c];
                if (!Number.isFinite(value)) throw new Error('Nonfinite raytrace channel');
                const error = Math.abs(value - ref.pixels[y][x][c]);
                maxError = Math.max(maxError, error);
                if (error > 1e-14) throw new Error('Raytrace numerical check failed');
            }
        }
    }
    if (upstreamError !== null && String(upstreamError) !== 'Error: bad result: expected length 20970 but got 20969') throw upstreamError;
    validation = {upstream: upstreamError === null ? 'passed' : 'serialization_length_mismatch',
                  upstream_error: upstreamError === null ? null : String(upstreamError),
                  supplemental: '2700 channels compared with upstream-passing V8 output',
                  max_abs_error: maxError, tolerance: 1e-14};
} else if (upstreamError !== null) {
    throw upstreamError;
}
print('@@QJS_BENCH@@' + JSON.stringify({test: filename, milliseconds: elapsed, validation}));
