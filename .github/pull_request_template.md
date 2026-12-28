## Summary

<!-- Describe what this PR changes and why. -->

## Change Class (see `spec/GOVERNANCE.md`)
- [ ] `change:A-minor` (non-breaking addition: new node, optional field, new error code, or required field with `normalize` inference)
- [ ] `change:B-major` (breaking change: rename/unit/semantic change — requires migration guide & `migrate` support)
- [ ] Docs / CI / Conformance / Evidence only

## Checklist
- [ ] 已阅读根目录 `AGENTS.md`，并在本地通过全部 6 项门禁（`pytest`/`unittest`、`schema selfcheck`、`L0`、`evidence verify`、`check_version_consistency`、`diff-profile`）
- [ ] Positive and negative conformance fixtures added (if schema/profile changed)
- [ ] `codes/codes.json` updated (if error/GAP codes added)
- [ ] Protocol identifiers remain lowercase (`crosscad-ir/1.x`, `crosscad-package/1`, `crosscad-evidence/1`)
- [ ] `NOTICE.md` updated for any migrated files (zero AGPL code copied)
- [ ] `CHANGELOG.md` updated (if contract/package behavior or version changed)
- [ ] 若改动 `evidence/`：已在分支内执行 `crosscad-ir matrix build --evidence evidence/ --out matrix/ --update-readme README.md`，并同步更新 `README.md` 静态计数、`spec/CONFORMANCE.md` 与 `tests/test_crosscad_ir.py`（零 `source == target` 自环）
- [ ] 若新增/修改 `handoff/` 或 `evidence/`：已核验 LF SHA-256 及物理/解析自洽（体积、对称面 `COG`、包围盒符号、`combine` 工具体 `merge_result: false`、零私有字段）
- [ ] 若修改了 L0~L3 能力状态，已同步更新 `spec/CONFORMANCE.md` 并附 `conformance run` 报告摘要
- [ ] Checked whether SW / Creo / CATIA repos need a follow-up dependency upgrade PR
