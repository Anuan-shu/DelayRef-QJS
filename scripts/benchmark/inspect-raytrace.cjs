// Independent V8 reference for the platform-sensitive SunSpider serialization check.
const fs = require('node:fs');
const vm = require('node:vm');
const crypto = require('node:crypto');
const path = require('node:path');
const root = path.resolve(__dirname, '../..');
const input = path.join(root, 'benchmarks/SunSpider/tests/sunspider-1.0.1/3d-raytrace.js');
const source = fs.readFileSync(input, 'utf8');
const context = vm.createContext({});
let upstreamError = null;
try { vm.runInContext(source, context, {filename: '3d-raytrace.js'}); }
catch (error) { upstreamError = String(error); }
const marker = 'var pixels = ';
const begin = context.testOutput.indexOf(marker) + marker.length;
const end = context.testOutput.indexOf(';', begin);
const pixels = JSON.parse(context.testOutput.slice(begin, end).replace(/,\s*]/g, ']'));
const result = {
  engine: 'Node.js / V8', node: process.version, v8: process.versions.v8,
  platform: process.platform, architecture: process.arch,
  input_sha256: crypto.createHash('sha256').update(source).digest('hex'),
  serialized_length: context.testOutput.length, upstream_error: upstreamError, pixels
};
fs.writeFileSync(path.join(root, 'benchmarks/SunSpider/raytrace-v8-reference.json'), JSON.stringify(result, null, 2));
console.log(JSON.stringify({node:result.node,v8:result.v8,length:result.serialized_length,upstream_error:upstreamError}));
