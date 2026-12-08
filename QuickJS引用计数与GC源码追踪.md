# QuickJS 引用计数与 GC 源码追踪

局部变量读取和栈顶复制各建立一份栈上的持有引用，丢弃栈顶则释放一份。对需要计数的值，增减发生在 JS_DupValue 和 JS_FreeValue 的内联实现里。对象的最后一份强引用消失时走归零释放，自动与显式的循环回收则都进入 JS_RunGC。

## 1  引用计数在哪里改

JSValue 是带类型标签的值。对象和普通字符串等带引用计数，整数、布尔值和 undefined 等为立即值。JS_VALUE_HAS_REF_COUNT(v) 通过标签区分两类值。下列代码用 __js_rc 从底层指针定位计数头。标签枚举见 quickjs.h 第 84–106 行。

*quickjs-master/quickjs.h  第 297、710–723、735–742 行*

```c
#define JS_VALUE_HAS_REF_COUNT(v) ((unsigned)JS_VALUE_GET_TAG(v) >= (unsigned)JS_TAG_FIRST)

static inline JSRefCountHeader *__js_rc(void *ptr)
{
    return (JSRefCountHeader *)((uint32_t *)ptr - 1);
}

static inline void JS_FreeValue(JSContext *ctx, JSValue v)
{
    if (JS_VALUE_HAS_REF_COUNT(v)) {
        JSRefCountHeader *p = __js_rc(JS_VALUE_GET_PTR(v));
        if (--p->ref_count <= 0) {
            __JS_FreeValue(ctx, v);
        }
    }
}

static inline JSValue JS_DupValue(JSContext *ctx, JSValueConst v)
{
    if (JS_VALUE_HAS_REF_COUNT(v)) {
        JSRefCountHeader *p = __js_rc(JS_VALUE_GET_PTR(v));
        p->ref_count++;
    }
    return (JSValue)v;
}
```

JS_DupValue 返回相同的 JSValue 表示。对引用计数值，它先给同一底层分配的计数加 1，调用者可以把返回值存到另一个槽位。JS_FreeValue 先减 1，源码用 <= 0 进入慢路径。合法的持有与释放配对下，最后一份强引用对应 1 → 0。对立即值，两者都跳过计数分支。

这里把需要在生命周期结束时释放一次的有效槽位称为一份持有引用。JS_FreeValue 接收的是值，解释器另外负责移动栈指针或替换槽位。

第 2 节所追踪的局部变量读取还有短指令 get_loc8 与 get_loc0～3 同样复制引用。带检查的 get_loc_check 先判断槽位是否未初始化，检查通过才执行相同的复制。对应实现见 quickjs.c 第 19074–19082、19194–19206 行。字节码栈效应见 quickjs-opcode.h 第 82、85、159 行。

## 2  局部变量读取、栈顶复制与丢弃

在 JS_CallInternal 的普通字节码帧中，var_buf 指向局部变量槽区，stack_buf 指向操作数栈底，sp 指向下一空槽。因此 sp[-1] 是当前栈顶，sp[0] 是下一次压栈的位置。

*出处  quickjs-master/quickjs.c  第 18342–18353 行*

```c
    var_buf = local_buf + arg_allocated_size;
    sf->var_buf = var_buf;
    sf->arg_buf = arg_buf;

    for(i = 0; i < b->var_count; i++)
        var_buf[i] = JS_UNDEFINED;

    stack_buf = var_buf + b->var_count;
    sf->var_refs = (JSVarRef **)(stack_buf + b->stack_size);
    for(i = 0; i < b->var_ref_count; i++)
        sf->var_refs[i] = NULL;
    sp = stack_buf;
```

*出处  quickjs-master/quickjs.c  第 19021–19029、18524–18527、18509–18512 行（各段按列出的行号摘录）*

```c
        CASE(OP_get_loc):
            {
                int idx;
                idx = get_u16(pc);
                pc += 2;
                sp[0] = JS_DupValue(ctx, var_buf[idx]);
                sp++;
            }
            BREAK;

        CASE(OP_dup):
            sp[0] = JS_DupValue(ctx, sp[-1]);
            sp++;
            BREAK;

        CASE(OP_drop):
            JS_FreeValue(ctx, sp[-1]);
            sp--;
            BREAK;
```

| 指令 | 执行后的持有关系 | 对象计数 |
| --- | --- | --- |
| OP_get_loc | var_buf[idx] 继续持有，新增一个操作数栈槽。 | +1 |
| OP_dup | 原栈顶继续持有，新栈顶也持有同一对象。 | +1 |
| OP_drop | 先释放栈顶引用，再缩栈。其他槽位继续持有。 | −1 |

例子中假定某个对象开始时只由局部变量槽持有。按 get_loc → dup → drop → drop 追踪，持有者依次是局部槽、局部槽加 1 个栈槽、局部槽加 2 个栈槽、局部槽加 1 个栈槽、局部槽。计数相应为 1 → 2 → 3 → 2 → 1。最后一份局部引用随后被释放时才会变为 0。

局部槽被覆盖时，set_value 写入新值后释放旧引用。普通函数退出时，解释器先关闭需要关闭的变量引用，再释放局部值和仍在有效栈区间内的值。出处为 quickjs.c 第 2724–2730、21307–21316 行。

## 3  最后一份引用释放后去哪里

对 OP_drop、局部槽替换或函数退出释放的对象，最后一次 JS_FreeValue 先把计数减到 0，再沿 __JS_FreeValue → __JS_FreeValueRT 进入按标签分派。下面摘录对象、字节码函数和模块共用的分支。

*出处  quickjs-master/quickjs.c  第 6626–6629、6594、6598–6606 行（各段按列出的行号摘录）*

```c
void __JS_FreeValue(JSContext *ctx, JSValue v)
{
    __JS_FreeValueRT(ctx->rt, v);
}

    case JS_TAG_OBJECT:

            JSGCObjectHeader *p = JS_VALUE_GET_PTR(v);
            if (rt->gc_phase != JS_GC_PHASE_REMOVE_CYCLES) {
                list_del(&p->link);
                list_add(&p->link, &rt->gc_zero_ref_count_list);
                js_rc(p)->mark = 1; /* indicate that the object is about to be freed */
                if (rt->gc_phase == JS_GC_PHASE_NONE) {
                    free_zero_refcount(rt);
                }
            }
```

在通常的 JS_GC_PHASE_NONE 阶段，对象从原 GC 链表移到 gc_zero_ref_count_list，并立即进入 free_zero_refcount。清空链表期间阶段为 JS_GC_PHASE_DECREF。若析构又释放了别的对象的最后一份引用，新归零对象进入同一链表，由当前循环继续处理。JS_GC_PHASE_REMOVE_CYCLES 期间，以上分支跳过普通归零入链，由循环回收阶段处理。

*出处  quickjs-master/quickjs.c  第 6542–6551、6520–6522 行（各段按列出的行号摘录）*

```c
    rt->gc_phase = JS_GC_PHASE_DECREF;
    for(;;) {
        el = rt->gc_zero_ref_count_list.next;
        if (el == &rt->gc_zero_ref_count_list)
            break;
        p = list_entry(el, JSGCObjectHeader, link);
        assert(js_rc(p)->ref_count == 0);
        free_gc_object(rt, p);
    }
    rt->gc_phase = JS_GC_PHASE_NONE;

    case JS_GC_OBJ_TYPE_JS_OBJECT:
        free_object(rt, (JSObject *)gp);
        break;
```

free_zero_refcount 中的循环调用 free_gc_object，后者在对象分支调用 free_object。该函数清理字段、调用类终结器并移出 GC 对象链表。无弱引用保留等情形时，最终由 js_free_rt 释放对象结构。普通数据属性的释放也会经 JS_FreeValueRT 递减子值。对应实现见 quickjs.c 第 6218–6236、6463–6515 行。

字符串等其他标签走各自的释放分支。普通字符串在该分支释放字符串或原子存储。对应实现见 quickjs.c 第 6571–6593、6609–6620 行。

## 4  自动和显式循环回收入口

### 自动入口  对象创建时检查分配阈值

JS_NewObjectFromShape 在分配 JSObject 前调用 js_trigger_gc。常规编译分支检查当前记录的分配字节数加本次对象大小是否超过阈值。超过后调用 JS_RunGC，随后按回收后的分配量重设阈值，大约为当前分配量的 1.5 倍。源码也保留 FORCE_GC_AT_MALLOC 条件编译分支。

*出处  quickjs-master/quickjs.c  第 5737–5740、1812–1830 行（各段按列出的行号摘录）*

```c
    js_trigger_gc(ctx->rt, sizeof(JSObject));
    p = js_malloc(ctx, sizeof(JSObject));
    if (unlikely(!p))
        goto fail;

static void js_trigger_gc(JSRuntime *rt, size_t size)
{
    BOOL force_gc;
#ifdef FORCE_GC_AT_MALLOC
    force_gc = TRUE;
#else
    force_gc = ((rt->malloc_ctx.malloc_state.malloc_size + size) >
                rt->malloc_gc_threshold);
#endif
    if (force_gc) {
#ifdef DUMP_GC
        printf("GC: size=%" PRIu64 "\n",
               (uint64_t)rt->malloc_ctx.malloc_state.malloc_size);
#endif
        JS_RunGC(rt);
        rt->malloc_gc_threshold = rt->malloc_ctx.malloc_state.malloc_size +
            (rt->malloc_ctx.malloc_state.malloc_size >> 1);
    }
}
```

### 显式入口  宿主 C API 与标准模块

C 宿主可以调用公开的 JS_RunGC(rt)。本项目的 qjs 命令行初始化了 std 模块，脚本可以导入该模块并调用 std.gc()。导出表把 gc 绑定到 js_std_gc，后者用当前上下文取得运行时后调用同一 C API。

*出处  quickjs-master/quickjs.h  第 395 行*

```c
void JS_RunGC(JSRuntime *rt);
```

*出处  quickjs-master/quickjs-libc.c  第 887–892、1706–1709 行（各段按列出的行号摘录）*

```c
static JSValue js_std_gc(JSContext *ctx, JSValueConst this_val,
                         int argc, JSValueConst *argv)
{
    JS_RunGC(JS_GetRuntime(ctx));
    return JS_UNDEFINED;
}

static const JSCFunctionListEntry js_std_funcs[] = {
    JS_CFUNC_DEF("exit", 1, js_std_exit ),
    JS_CFUNC_DEF("gc", 0, js_std_gc ),
    JS_CFUNC_DEF("evalScript", 1, js_evalScript ),
```

## 5  两个入口汇合后的循环回收

自动阈值检查与显式调用都进入 JS_RunGC，再调用 JS_RunGCInternal(rt, TRUE)。内部先清理弱引用相关结构，随后依次执行 gc_decref、gc_scan 和 gc_free_cycles。

*出处  quickjs-master/quickjs.c  第 6938–6961 行*

```c
static void JS_RunGCInternal(JSRuntime *rt, BOOL remove_weak_objects)
{
    if (remove_weak_objects) {
        /* free the weakly referenced object or symbol structures, delete
           the associated Map/Set entries and queue the finalization
           registry callbacks. */
        gc_remove_weak_objects(rt);
    }
    
    /* decrement the reference of the children of each object. mark =
       1 after this pass. */
    gc_decref(rt);

    /* keep the GC objects with a non zero refcount and their childs */
    gc_scan(rt);

    /* free the GC objects in a cycle */
    gc_free_cycles(rt);
}

void JS_RunGC(JSRuntime *rt)
{
    JS_RunGCInternal(rt, TRUE);
}
```

| 阶段 | 源码中的动作 | quickjs.c 行号 |
| --- | --- | --- |
| gc_decref | 临时扣除 GC 对象间的子引用，把试减后计数为 0 的对象移入 tmp_obj_list。 | 6810–6840 |
| gc_scan | 从试减后仍有计数的对象继续恢复其子引用，把被保留的对象移回 gc_obj_list。 | 6842–6877 |
| gc_free_cycles | 处理仍在 tmp_obj_list 中的对象，并清理循环释放阶段保留的结构。 | 6879–6936 |

第 2 节的操作数栈临时引用在原版中已经进入实际计数。当调用帧中的局部槽、操作数栈槽或宿主仍持有对象时，试减 GC 对象内部的边不会扣除这些来自对象图外部的持有。对于延迟引用计数实验，这是必须保留的存活信息。

定位边界时还可区分运行时销毁。JS_FreeRuntime 直接调用 JS_RunGCInternal(rt, FALSE)，避免该步骤因处理弱引用而创建新的 FinalizationRegistry 作业。出处为 quickjs.c 第 2479–2481 行。

*出处  quickjs-master/qjs.c  第 118 行*

```c
    js_init_module_std(ctx, "std");
```

*PowerShell 验证  从项目根目录运行，输出 OK。*

```powershell
./build/baseline/qjs.exe -m -e 'import * as std from "std"; std.gc(); print("OK");'
```
