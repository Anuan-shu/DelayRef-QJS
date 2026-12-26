/* 测试与启用 CONFIG_DEFERRED_RC 的 qjs 共用同一条加载路径。 */
#include "../quickjs.c"
#include "../quickjs-libc.h"

#ifdef NDEBUG
#error "test_borrow requires assertions"
#endif

static int refs(JSValueConst v)
{
    assert(JS_VALUE_HAS_REF_COUNT(v));
    return __js_rc(JS_VALUE_GET_PTR(v))->ref_count;
}

static void test_borrow(JSContext *ctx)
{
    JSBytecodeVarDef defs[3] = { 0 };
    JSFunctionBytecode bc = {
        .arg_count = 1, .var_count = 2, .stack_size = 4, .vardefs = defs,
    };
    JSValue arg = JS_NewObject(ctx);
    JSValue locals[] = { JS_DupValue(ctx, arg), JS_NewString(ctx, "text") };
    JSStackFrame sf = { .arg_buf = &arg, .var_buf = locals };
    JSValue stack[4], taken;
    uint32_t table[4] = { 9, 9, 9, 9 };
    JSBorrowStack s;

    assert(borrow_table_size(&bc) == sizeof(table));
    borrow_init(&s, &bc, stack, table);
    assert(!s.active && !table[0] && !table[1] && !table[2] && !table[3]);
    borrow_load(ctx, &s, stack, &sf, TRUE, 0);
    borrow_copy(ctx, &s, stack + 1, stack);
    borrow_load(ctx, &s, stack + 2, &sf, FALSE, 0);
    assert(s.active == 3 && refs(arg) == 2);
    assert(table[0] == 1 && table[1] == 1 && table[2] == 2);
    borrow_move(&s, stack + 3, stack + 2);
    assert(!table[2] && table[3] == 2 && JS_IsUndefined(stack[2]));
    assert(s.active == 3 && refs(arg) == 2);

    /* 参数槽和局部槽指向同一对象。覆盖参数前，只给来自参数槽的两个副本补计数。 */
    borrow_protect_source(ctx, &s, stack + 4, TRUE, 0);
    assert(!table[0] && !table[1] && table[3] == 2);
    assert(s.active == 1 && refs(arg) == 4);
    borrow_ensure_owned(ctx, &s, stack, "already_owned");
    assert(refs(arg) == 4);
    borrow_drop(ctx, &s, stack + 3, "drop");
    assert(!s.active && !table[3] && refs(arg) == 4);
    borrow_drop(ctx, &s, stack + 1, "drop");
    taken = borrow_take_owned(ctx, &s, stack);
    assert(JS_IsUndefined(stack[0]) && refs(taken) == 3);
    JS_FreeValue(ctx, taken);

    borrow_load(ctx, &s, stack, &sf, FALSE, 0);
    taken = borrow_take_owned(ctx, &s, stack);
    assert(!s.active && !table[0] && refs(taken) == 3);
    JS_FreeValue(ctx, taken);
    borrow_load(ctx, &s, stack, &sf, TRUE, 0);
    borrow_load(ctx, &s, stack + 1, &sf, FALSE, 0);
    borrow_ensure_all_owned(ctx, &s, stack + 2);
    assert(!s.active && refs(arg) == 4);
    borrow_drop(ctx, &s, stack + 1, "drop");
    borrow_drop(ctx, &s, stack, "drop");

    /* 两个槽可以借用同一对象的不同来源。交换后按新位置保护来源。 */
    borrow_load(ctx, &s, stack, &sf, TRUE, 0);
    borrow_load(ctx, &s, stack + 1, &sf, FALSE, 0);
    borrow_swap_sources(&s, stack, stack + 1);
    assert(table[0] == 2 && table[1] == 1 && s.active == 2);
    borrow_protect_source(ctx, &s, stack + 2, TRUE, 0);
    assert(table[0] == 2 && !table[1] && refs(arg) == 3);
    borrow_drop(ctx, &s, stack + 1, "drop");
    assert(borrow_to_bool(ctx, &s, stack) == 1);
    assert(!s.active && refs(arg) == 2);

    /* 快路径的指令入口保留借用。调用、类型转换等保守路径必须保护
       整个有效栈，包括本条指令的操作数下方仍然存活的借用。 */
    const uint8_t fallback[] = {
        OP_call, OP_tail_call, OP_array_from, OP_to_propkey,
        OP_add_loc, OP_inc_loc, OP_dec_loc, OP_put_var_ref, OP_eval
    };
    for (size_t i = 0; i < countof(fallback); i++) {
        borrow_load(ctx, &s, stack, &sf, TRUE, 0);
        stack[1] = JS_NULL;
        borrow_load(ctx, &s, stack + 2, &sf, FALSE, 0);
        borrow_prepare_opcode(ctx, &s, stack + 3, OP_null);
        borrow_prepare_opcode(ctx, &s, stack + 3, OP_set_arg);
        borrow_prepare_opcode(ctx, &s, stack + 3, OP_get_field);
        borrow_prepare_opcode(ctx, &s, stack + 3, OP_put_array_el);
        borrow_prepare_opcode(ctx, &s, stack + 3, OP_swap);
        borrow_prepare_opcode(ctx, &s, stack + 3, OP_if_false);
        assert(s.active == 2 && refs(arg) == 2);
        int op = borrow_prepare_opcode(ctx, &s, stack + 3, fallback[i]);
        assert(op == fallback[i] && !s.active && refs(arg) == 4);
        assert(!table[0] && !table[2] && JS_IsNull(stack[1]));
        borrow_drop(ctx, &s, stack + 2, "drop");
        borrow_drop(ctx, &s, stack, "drop");
    }

    /* 模拟普通帧退出。只丢弃两端的借用，保留中间的拥有值交给原清理流程。 */
    borrow_load(ctx, &s, stack, &sf, TRUE, 0);
    stack[1] = JS_DupValue(ctx, arg);
    borrow_load(ctx, &s, stack + 2, &sf, FALSE, 0);
    borrow_discard_frame(&s, stack + 3);
    assert(!s.active && !table[0] && !table[2] && refs(arg) == 3);
    assert(JS_IsUndefined(stack[0]) && JS_IsUndefined(stack[2]));
    assert(JS_VALUE_GET_PTR(stack[1]) == JS_VALUE_GET_PTR(arg));
    JS_FreeValue(ctx, stack[1]);

    /* 被捕获的槽和非对象值仍按原有规则计数。 */
    defs[1].is_captured = TRUE;
    borrow_load(ctx, &s, stack, &sf, FALSE, 0);
    borrow_copy(ctx, &s, stack + 1, stack);
    assert(!s.active && refs(arg) == 4);
    borrow_drop(ctx, &s, stack + 1, "drop");
    borrow_drop(ctx, &s, stack, "drop");
    borrow_load(ctx, &s, stack, &sf, FALSE, 1);
    assert(!s.active && refs(locals[1]) == 2);
    borrow_drop(ctx, &s, stack, "drop");
    assert(refs(locals[1]) == 1);

    /* HTMLDDA 是对象，但条件判断为假。借用和拥有两种路径应给出相同结果。 */
    JS_SetIsHTMLDDA(ctx, arg);
    borrow_load(ctx, &s, stack, &sf, TRUE, 0);
    assert(borrow_to_bool(ctx, &s, stack) == 0 && !s.active && refs(arg) == 2);
    borrow_load(ctx, &s, stack, &sf, FALSE, 0);
    assert(borrow_to_bool(ctx, &s, stack) == 0 && refs(arg) == 2);

    bc.func_kind = JS_FUNC_ASYNC_GENERATOR;
    assert(!borrow_table_size(&bc));
    borrow_init(&s, &bc, stack, NULL);
    borrow_load(ctx, &s, stack, &sf, TRUE, 0);
    assert(!s.source && !s.active && refs(arg) == 3);
    borrow_drop(ctx, &s, stack, "drop");
    assert(refs(arg) == 2);
    JS_FreeValue(ctx, locals[1]);
    JS_FreeValue(ctx, locals[0]);
    JS_FreeValue(ctx, arg);
}

/* 逐条执行栈指令，不依赖编译器是否恰好生成某个排列。输出字符串从栈底
   到栈顶列出原参数编号。让对象轮流占据每个输入位置，其余位置放整数。 */
static void test_stack_ops(JSContext *ctx)
{
    static const struct {
        uint8_t op, inputs;
        const char *output;
    } cases[] = {
        { OP_drop, 1, "" }, { OP_nip, 2, "1" }, { OP_nip1, 3, "12" },
        { OP_nip_catch, 3, "2" },
        { OP_dup, 1, "00" }, { OP_dup1, 2, "001" },
        { OP_dup2, 2, "0101" }, { OP_dup3, 3, "012012" },
        { OP_insert2, 2, "101" }, { OP_insert3, 3, "2012" },
        { OP_insert4, 4, "30123" }, { OP_perm3, 3, "102" },
        { OP_perm4, 4, "2013" }, { OP_perm5, 5, "30124" },
        { OP_swap, 2, "10" }, { OP_swap2, 4, "2301" },
        { OP_rot3l, 3, "120" }, { OP_rot3r, 3, "201" },
        { OP_rot4l, 4, "1230" }, { OP_rot5l, 5, "12340" },
    };
    /* 复用编译器生成的参数定义和栈容量。调用期间临时换入测试字节码。 */
    const char src[] = "(function(a,b,c,d,e){return [a,b,c,d,e,a]})";
    JSValue fn = JS_Eval(ctx, src, sizeof(src) - 1, "<stack>", JS_EVAL_TYPE_GLOBAL);
    assert(JS_IsFunction(ctx, fn));
    JSFunctionBytecode *bc = JS_VALUE_GET_OBJ(fn)->u.func.function_bytecode;
    uint8_t *saved = bc->byte_code_buf;
    int saved_len = bc->byte_code_len;
    assert(bc->stack_size >= 6 && bc->arg_count == 5 && bc->vardefs);
    for (size_t i = 0; i < countof(cases); i++) {
        uint8_t code[32], *p = code;
        int n = strlen(cases[i].output);
        if (cases[i].op == OP_nip_catch) {
            *p++ = OP_catch;
            put_u32(p, 4 + 3 * cases[i].inputs + 1);
            p += 4;
        }
        for (int k = 0; k < cases[i].inputs; k++) {
            *p++ = OP_get_arg;
            put_u16(p, k);
            p += 2;
        }
        *p++ = cases[i].op;
        /* 构造数组会给留下的每份借用补计数，便于核对对象的实际引用数。 */
        *p++ = OP_array_from;
        put_u16(p, n);
        p += 2;
        *p++ = OP_return;
        for (int pos = 0; pos < cases[i].inputs; pos++) {
            JSValue args[5];
            for (int k = 0; k < 5; k++)
                args[k] = k == pos ? JS_NewObject(ctx) : JS_NewInt32(ctx, k);
            bc->byte_code_buf = code;
            bc->byte_code_len = p - code;
            JSValue result = JS_Call(ctx, fn, JS_UNDEFINED, 5, args);
            bc->byte_code_buf = saved;
            bc->byte_code_len = saved_len;
            assert(JS_IsArray(ctx, result));
            int expected = 1;
            for (int j = 0; j < n; j++) {
                int index = cases[i].output[j] - '0';
                JSValue val = JS_GetPropertyUint32(ctx, result, j);
                assert(JS_StrictEq(ctx, val, args[index]));
                JS_FreeValue(ctx, val);
                expected += index == pos;
            }
            assert(refs(args[pos]) == expected);
            JS_FreeValue(ctx, result);
            assert(refs(args[pos]) == 1);
            JS_FreeValue(ctx, args[pos]);
        }
    }
    JS_FreeValue(ctx, fn);
}

/* 让真实字节码走过赋值、异常、返回及保守补计数路径。 */
static void test_interpreter(JSContext *ctx)
{
    const char *filename = "tests/test_borrow.js";
    size_t len;
    uint8_t *buf = js_load_file(ctx, &len, filename);
    assert(buf);
    JSValue result = JS_Eval(ctx, (const char *)buf, len, filename, JS_EVAL_TYPE_GLOBAL);
    js_free(ctx, buf);
    if (JS_IsException(result)) {
        js_std_dump_error(ctx);
        abort();
    }
    JS_FreeValue(ctx, result);
    JS_RunGC(JS_GetRuntime(ctx));
}

int main(void)
{
    JSRuntime *rt = JS_NewRuntime();
    JSContext *ctx;
    assert(rt);
    ctx = JS_NewContext(rt);
    assert(ctx);
    test_borrow(ctx);
    test_stack_ops(ctx);
    test_interpreter(ctx);
    JS_FreeContext(ctx);
    JS_FreeRuntime(rt);
    puts("PASS: operand stack borrow operations and interpreter paths");
    return 0;
}
