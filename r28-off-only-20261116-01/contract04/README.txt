portable OFF 合同04｜先封存的精确所有权修复｜2026-11-15
当前仅作者包装器验证通过，待独立审阅；没有Linux、SUT执行或服务器放行。固定SUT仍40c0e2a0b3f965cea30c6b6670436c359449dcc04639f62ad62d48e7a7666286；03/02/r28/r29保持原字节。
独立03复核原档75b5edfd1e2f43bcfc97b50f46bed1246435a1c1e92f8a74a20678972420598e（211成员/210清单）已只读重开；24组129断言不是缺陷全关，仍开放P2-STDERR-SINK-BEFORE-POPEN。回执与FINDINGS按原字节附references。
04在open app.stderr成功时立即记录coordinator_before_Popen所有权；取得Popen对象后才记saved_application_Popen。finally无论proc是否取得均独立有界close/observe该sink，记录closure_owner、closed及异常；close失败保留原启动错误并写FAIL，不把进程未取得当作无资源。已有Popen资源清理仍保留。
精确13断言：先执行03实际cleanup_all AST复现持有真实file仍open；04直接finalize和实际04 run函数在Popen构造失败、close同时失败、取得对象后EOF、open本身失败四类状态下，检查最终FAIL/原错误/真实held file关闭/所有权转移。Popen为明确double，无实际SUT/Node进程；测试可提取同SHA SUT字节到新source但绝不导入执行。另在新04代码运行继承28包装器反例通过，共41作者断言（两个套件分列），SUT HTTP/provider0。首次sink04-run01因测试目录过长碰到Windows路径限制，原FAIL保留；缩短夹具子目录后run02通过，非修改SUT。
精确入口：python -B test_sink_ownership.py --out <新合同外绝对目录> --old03-source <冻结03/run_portable_off_contract.py>
继承入口：python -B test_wrapper_precision.py --out <新合同外绝对目录>
未来完整合同入口/依赖/180秒协作预算沿03（现有CPython3.14.x，Linux Node24.22.1/Windows Node24.21.0，无安装）。64断言/74统一HTTP仍仅预期，本04未执行完整合同或Linux。P1正常ModuleNotFoundError探测与禁用加载分桶、实际registry/platform约束不变。HTTP桥别名观测不是全应用无loop/Proactor结论。资源close/wait有界最佳尝试，不保证任意OS卡死或全部磁盘写入失败时持久化。
本包在r30开发前封存，只交接总控，不重复送QA/服务器。r30代码另目录，不混入本合同。旧r8 20/22及关闭/资源/并发/平台边界保留。
