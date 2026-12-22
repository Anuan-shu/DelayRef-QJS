# 在 Windows 的 quickjs-master 目录下运行以下命令
# make -f tests/borrow.mk CONFIG_WIN32=y CROSS_PREFIX= -j4 test-borrow
# 测试使用独立的目标文件目录，避免复用其他构建的追踪开关。
override OBJDIR := .obj/borrow
include Makefile

.PHONY: test-borrow
test-borrow: $(OBJDIR)/test_borrow$(EXE)
	./$<

# 测试直接包含 quickjs.c 以访问解释器内部函数，链接时排除 quickjs.o。
$(OBJDIR)/tests/test_borrow.o: CFLAGS += -DCONFIG_DEFERRED_RC
$(OBJDIR)/test_borrow$(EXE): $(OBJDIR)/tests/test_borrow.o $(filter-out $(OBJDIR)/quickjs.o,$(QJS_LIB_OBJS))
	$(CC) $(LDFLAGS) -o $@ $^ $(LIBS)
