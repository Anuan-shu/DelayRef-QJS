import * as std from 'std';

function make() {
    const obj = { n: 7 };
    if (obj.n !== 7) throw Error('object changed');
    return obj;
}
function dropResult() {
    const target = { get value() { return make(); } };
    void target.value;
}
function makeCycle() {
    const a = {};
    const b = {};
    a.peer = b;
    b.peer = a;
}
dropResult();
makeCycle();
std.gc();
print('rc-stats smoke OK');
