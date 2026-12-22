/* 在字节码解释器启用借用之前，直接测试内部引用管理操作。 */
#include "../quickjs.c"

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

int main(void)
{
    JSRuntime *rt = JS_NewRuntime();
    JSContext *ctx;
    assert(rt);
    ctx = JS_NewContext(rt);
    assert(ctx);
    test_borrow(ctx);
    JS_FreeContext(ctx);
    JS_FreeRuntime(rt);
    puts("PASS: operand stack borrow operations");
    return 0;
}
