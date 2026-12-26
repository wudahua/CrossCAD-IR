## Summary

<!-- Describe what this PR changes and why. -->

## Change Class (see `spec/GOVERNANCE.md`)
- [ ] `change:A-minor` (non-breaking addition: new node, optional field, new error code, or required field with `normalize` inference)
- [ ] `change:B-major` (breaking change: rename/unit/semantic change — requires migration guide & `migrate` support)
- [ ] Docs / CI / Conformance / Evidence only

## Checklist
- [ ] Positive and negative conformance fixtures added (if schema/profile changed)
- [ ] `codes/codes.json` updated (if error/GAP codes added)
- [ ] Protocol identifiers remain lowercase (`crosscad-ir/1.x`, `crosscad-package/1`)
- [ ] `NOTICE.md` updated for any migrated files (zero AGPL code copied)
- [ ] `CHANGELOG.md` updated
- [ ] 若修改了 L0~L3 能力状态，已同步更新 `spec/CONFORMANCE.md` 并附 `conformance run` 报告摘要
- [ ] Checked whether SW / Creo / CATIA repos need a follow-up dependency upgrade PR
