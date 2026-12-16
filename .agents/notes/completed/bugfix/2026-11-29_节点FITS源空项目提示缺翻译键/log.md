# 节点FITS源空项目提示缺翻译键

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，缺陷已复现、未修复（2026-12-06 建档）。
- 目标：项目没有素材时，节点 FITS 源下拉的空态提示按当前界面语言显示；当前 `fits.emptyFolder` 在中英公开字典里都不存在。
- 当前进度：2026-12-06 静态核对 `frontend/src/features/nodes/sources/fitsSource.tsx:269` 使用 `t('fits.emptyFolder')` 作为下拉空态；`frontend/src/i18n/locales/en/assets.json:127` 与 `zh/assets.json:127` 只有 `assetLibrary.projectUi.emptyFolder`，无 `fits.emptyFolder`。
- 剩余工作：决定修法并实施；补齐后在真实宿主空项目下拉确认。
- 待决定事项：补键还是复用既有键（两种文案语义不同，需用户或主 Agent 选择）。

## 当前需求

- R1：节点 FITS 源下拉在项目无素材时显示当前界面语言的空态提示，不出现裸键名（来源历史 PRD 的双语显示要求；无单独用户确认记录，属归档需求）。
- 约束：公开前端字面键必须在两种语言的公开字典中存在，由 `tests/packaging/test_frontend_translation_keys.py` 门禁。

## 方案与决策

- 现状事实：该键在 HEAD 已被使用，`git status --porcelain frontend locales` 为空，因此不是本阶段未提交改动引入，属既有缺陷；缺的是中英两侧同一键。
- 修法一：在 `frontend/src/i18n/locales/{en,zh}/assets.json` 新增 `fits.emptyFolder`，文案可写成 FITS 源专属空态（如「项目为空，可添加文件夹或素材」的 FITS 版本）。
- 修法二：把调用点改为已有的 `assetLibrary.projectUi.emptyFolder`，值已存在（英文 `This project is empty. Add a folder or asset.`），语义由 FITS 源专属降为通用项目空态。
- 历史记录只登记「待用户确认」，未记录选择；本 Feature 不替用户选文案。

## 验收场景

### S1：空项目下拉显示当前语言提示

- 前置条件：项目内无素材，节点已加载并展开 FITS 源控件。
- 操作与输入：打开节点 FITS 源下拉，分别在中文与英文界面查看空态。
- 预期结果：两种语言都显示本地化空态文案，不出现 `fits.emptyFolder` 裸键名，也不回退成英文。
- 当前验证：失败。2026-12-06 运行 `uv run pytest tests/packaging/test_frontend_translation_keys.py -q` 得 1 failed / 1 passed，失败信息 `missing public en translations: ['fits.emptyFolder']`。
- 未覆盖项：真实宿主空项目下拉的实际渲染与换行；修复后的回归未做（缺陷尚未修）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/bugfix/2026-11-29_节点FITS源空项目提示缺翻译键/log.md`｜从归档 Feature「节点双语与本地化跟进」拆出本单一缺陷场景并建档。
- 待改未改：`frontend/src/features/nodes/sources/fitsSource.tsx:269` 或 `frontend/src/i18n/locales/en/assets.json`、`zh/assets.json`。
- 门禁：`tests/packaging/test_frontend_translation_keys.py` 当前为红。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从历史归档 Feature「节点双语与本地化跟进」中拆出；本 lane 实测复现该门禁失败，确认是 HEAD 既有缺陷且中英两侧同时缺失，仍未修复。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/bugfix/2026-11-29_节点FITS源空项目提示缺翻译键` → `completed/bugfix/2026-11-29_节点FITS源空项目提示缺翻译键`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：源控件已迁到 `frontend/src/node_components/selectionWidget.tsx:96`，仍调用 `t('fits.emptyFolder')`；`assets.json` 只有 `assetLibrary.projectUi.emptyFolder`，键缺失问题未见修复记录。
- 已完成与证据：本文件记录 2026-12-06 的静态核对；本次只读复核了调用点与 `assets.json` 现有 emptyFolder 键。
- 未完成与遗留：缺键是否仍在与修法（补键或复用既有键）未定；文档与提案措辞未对齐
- 未执行验证：真实宿主空项目下拉未确认
- 承接：后续承接待定（需先决定键位语义）
