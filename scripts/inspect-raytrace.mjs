import * as std from 'std';
try { std.loadScript('benchmarks/SunSpider/tests/sunspider-1.0.1/3d-raytrace.js'); }
catch (e) { print('Upstream check:', String(e)); }
const ref = JSON.parse(std.loadFile('benchmarks/SunSpider/raytrace-v8-reference.json'));
const marker = 'var pixels = ';
const begin = testOutput.indexOf(marker) + marker.length;
const end = testOutput.indexOf(';', begin);
const actual = JSON.parse(testOutput.slice(begin, end).replace(/,\s*]/g, ']'));
let different = 0, maxAbs = 0;
for (let y=0; y<30; y++) for (let x=0; x<30; x++) for (let c=0; c<3; c++) {
    const d = Math.abs(actual[y][x][c] - ref.pixels[y][x][c]);
    if (d) different++;
    maxAbs = Math.max(maxAbs, d);
}
print(JSON.stringify({qjs_length:testOutput.length,reference_length:ref.serialized_length,channels:2700,different,max_abs_error:maxAbs}));
