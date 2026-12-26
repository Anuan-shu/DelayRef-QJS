/* 测试程序注入真实借用。也可用普通 qjs 执行同一脚本核对结果。 */
function check(ok, message) {
    if (!ok) throw new Error(message);
}

function overwriteArg(obj) {
    let a = obj;
    return [obj, obj, a, obj = null];
}
function overwriteLocal() {
    let a = { key: 100 };
    return [a, a, a = null];
}
function assignSelf(a) {
    return [a, a = a, a];
}
function transfer(x, unused) {
    let y = x;
    x = null;
    return y;
}
function throwValue(x) {
    throw x;
}
function uninitialized(x) {
    try {
        // 读取未初始化的 y 时，栈上还有从参数槽借来的 x。
        let y = [x, y];
        return y;
    } catch (e) {
        check(e instanceof ReferenceError, "unexpected exception");
        return x;
    }
}
function indirect(x) {
    // 非严格模式下 arguments[0] 也能覆盖参数。
    return [x, arguments[0] = null, x];
}
function nested(x) {
    function clear(y) { y = null; }
    return [x, clear(x), x];
}
function arithmetic(x) {
    let a = x;
    return [a, ++a, a];
}
function* suspended(x) {
    yield x;
    return x;
}

(function () {
    const obj = { key: 100, valueOf() { return this.key; } };
    let r = overwriteArg(obj);
    check(r[0] === obj && r[1] === obj && r[2] === obj && r[3] === null, "arg");
    r = overwriteLocal();
    check(r[0] === r[1] && r[0].key === 100 && r[2] === null, "local");
    r = assignSelf(obj);
    check(r[0] === obj && r[1] === obj && r[2] === obj, "self assignment");
    check(transfer(obj) === obj, "copied arguments and return");
    try {
        throwValue(obj);
        throw new Error("missing throw");
    } catch (e) {
        check(e === obj, "thrown object");
    }
    check(uninitialized(obj) === obj, "catch and restart");
    r = indirect(obj);
    check(r[0] === obj && r[1] === null && r[2] === null, "mapped arguments");
    r = nested(obj);
    check(r[0] === obj && r[1] === undefined && r[2] === obj, "nested call");
    r = arithmetic(obj);
    check(r[0] === obj && r[1] === 101 && r[2] === 101, "numeric conversion");
    const it = suspended(obj);
    check(it.next().value === obj && it.next().value === obj, "generator");
})();
