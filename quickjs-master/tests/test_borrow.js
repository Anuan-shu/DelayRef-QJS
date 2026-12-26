/* 分别用开启和关闭借用加载的 qjs 执行，核对两种模式下的对象身份和异常。 */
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
function captured(x) {
    // 闭包可以直接改写 x，加载时必须保留原来的强引用。
    function clear() { x = null; }
    return [x, clear(), x];
}
function wideSlots(a, b, c, d, x) {
    // 覆盖编号大于 3 的形参和局部变量，检查操作数和来源编号。
    var u = a, v = b, w = c, z = d, y = x;
    return [u, v, w, z, y, x, y = null, x = null];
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

function truth(x) {
    if (x) return 1;
    return 0;
}
function discard(x) {
    void x;
    return !x;
}
function readFast(box, items, i) {
    return box.key + items[i + 1] + items.length;
}
function storeFast() {
    let x = { key: 42 }, box = { value: null }, items = [null];
    box.value = x;
    items[0] = x;
    x = null;
    return box.value === items[0] && items[0].key === 42;
}
function stackValues(x, y) {
    // 赋值表达式保留栈顶，解构、交换和短路求值会移动或复制临时值。
    let box = { value: null }, a = [null, null];
    let first = (a[0] = box.value = x);
    [a[0], a[1]] = [y, a[0]];
    return [first, box.value, a[0], a[1], x && y, y || x, x = null, y = null];
}
function slowPaths(x) {
    let calls = 0;
    const proxy = new Proxy({ value: x }, {
        get(target, key) { calls++; return target[key]; },
        set(target, key, value) { calls++; target[key] = value; return true; }
    });
    const key = { toString() { return "value"; } };
    proxy[key] = x;
    const before = proxy.value;
    proxy.value = x;
    check(proxy[key] === x && before === x && calls === 4, "proxy and key conversion");
    const box = { get value() { throw x; } };
    try {
        return [x, box.value];
    } catch (e) {
        check(e === x, "throwing getter");
    }
    return true;
}

(function () {
    const obj = { key: 100, valueOf() { return this.key; } };
    check(truth(obj) && !truth(null) && !truth(0) && !discard(obj), "boolean");
    check(typeof obj === "object" && typeof truth === "function", "typeof");
    check(obj !== null && obj !== 1 && 1 !== obj && obj === obj, "strict equality");
    check(readFast(obj, [5, 6], 0) === 108 && storeFast(), "fast paths");
    const other = {};
    const values = stackValues(obj, other);
    check(values[0] === obj && values[1] === obj && values[2] === other &&
          values[3] === obj && values[4] === other && values[5] === other &&
          values[6] === null && values[7] === null, "stack operations");
    check(slowPaths(obj), "slow paths");
    let r = overwriteArg(obj);
    check(r[0] === obj && r[1] === obj && r[2] === obj && r[3] === null, "arg");
    r = overwriteLocal();
    check(r[0] === r[1] && r[0].key === 100 && r[2] === null, "local");
    r = assignSelf(obj);
    check(r[0] === obj && r[1] === obj && r[2] === obj, "self assignment");
    check(transfer(obj) === obj, "copied arguments and return");
    r = captured(obj);
    check(r[0] === obj && r[1] === undefined && r[2] === null, "captured argument");
    r = wideSlots(1, 2, 3, 4, obj);
    check(r[0] === 1 && r[3] === 4 && r[4] === obj && r[5] === obj &&
          r[6] === null && r[7] === null, "wide slots");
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
