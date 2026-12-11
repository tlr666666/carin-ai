"""契约层：验收项、范围地图、需求覆盖。

这一层只回答三个问题：
1. 这个需求的验收项有哪些（scope_map 优先，退回 PRD 的 AC 行）
2. 范围地图有没有漏项、有没有凭空多出来的验收项
3. coverage.json 是否把「验收项 → Plan → 文件 → 测试 → 断言」一一对上
"""

import re

from . import catalog, store

AC_ID = re.compile(r'AC-\d+')

# 从 PRD 里抠验收项编号，形如「- AC-1：」或「- [ ] AC-1:」
AC_LINE = re.compile(r'^\s*-\s*(?:\[[ xX]\]\s*)?(AC-\d+)\s*[:：]', re.MULTILINE)


def prdIds(root, project):
    text = store.readText(root, catalog.artifactPath(project, 'prd')) or ''
    return AC_LINE.findall(text)


def scopeMap(root, project):
    return store.readJson(root, catalog.artifactPath(project, 'scope_map'))


def requirements(root, project):
    """验收项来源：scope_map 有就用它，否则退回 PRD。"""
    scope = scopeMap(root, project)
    if isinstance(scope, dict) and isinstance(scope.get('requirements'), list):
        ids = [
            item.get('id')
            for item in scope['requirements']
            if isinstance(item, dict) and isinstance(item.get('id'), str) and item['id'].strip()
        ]
        if ids:
            return ids
    return prdIds(root, project)


def validateScope(scope, expected):
    """范围地图校验；expected 是 PRD 里的验收项编号列表。"""
    if not isinstance(scope, dict):
        return ['范围地图必须是 JSON 对象（04-scope/scope_map.json）']
    if type(scope.get('schema')) is not int or scope['schema'] != 1:
        return ['范围地图必须包含 "schema": 1']

    items = scope.get('requirements')
    if not isinstance(items, list) or not items:
        return ['范围地图的 requirements 必须是非空数组']

    reasons = []
    seen = set()
    for position, item in enumerate(items):
        if not isinstance(item, dict):
            reasons.append(f'requirements[{position}] 必须是对象')
            continue
        rid = item.get('id')
        if not isinstance(rid, str) or not AC_ID.fullmatch(rid):
            reasons.append(f'requirements[{position}] 的 id 非法：{rid!r}（应形如 AC-1）')
            continue
        if rid in seen:
            reasons.append(f'范围地图里 id 重复：{rid}')
        seen.add(rid)
        acceptance = item.get('acceptance')
        if not isinstance(acceptance, str) or not acceptance.strip():
            reasons.append(f'{rid} 缺少验收标准 acceptance')

    for field in ('files', 'nonGoals'):
        if not isinstance(scope.get(field, []), list):
            reasons.append(f'{field} 必须是数组')

    missing = [item for item in expected if item not in seen]
    if missing:
        reasons.append(f'范围地图没有覆盖：{", ".join(missing)}')
    extra = sorted(item for item in seen if item not in expected)
    if extra:
        reasons.append(f'范围地图包含需求中没有的验收项：{", ".join(extra)}')
    return reasons


def coverageDoc(root, project):
    return store.readJson(root, catalog.artifactPath(project, 'coverage'))


def checkCoverage(spec, coverage, expected):
    """覆盖表校验：每个验收项恰好一行，且映射到存在的 Plan、真实文件与测试。"""
    if not isinstance(coverage, dict):
        return ['缺少覆盖文件（shared/coverage.json）或格式错误']
    if type(coverage.get('schema')) is not int or coverage['schema'] != 1:
        return ['覆盖文件必须包含 "schema": 1']

    rows = coverage.get('rows')
    if not isinstance(rows, list) or not rows:
        return ['覆盖文件的 rows 必须是非空数组']

    known = {
        item.get('id')
        for item in (spec.get('plans') or [])
        if isinstance(item, dict) and item.get('id')
    }

    reasons = []
    seen = {}
    for position, row in enumerate(rows):
        if not isinstance(row, dict):
            reasons.append(f'rows[{position}] 必须是对象')
            continue
        rid = row.get('requirement')
        if rid not in expected:
            reasons.append(f'rows[{position}] 引用了不存在的验收项：{rid}')
        if rid in seen:
            reasons.append(f'验收项 {rid} 在覆盖表中出现了多次')
        seen[rid] = row

        plans = row.get('plans')
        if not isinstance(plans, list) or not plans:
            reasons.append(f'{rid} 没有对应任何 Plan')
        else:
            for pid in plans:
                if pid not in known:
                    reasons.append(f'{rid} 指向了不存在的 Plan：{pid}')

        for field in ('files', 'tests', 'assertions'):
            value = row.get(field)
            if not isinstance(value, list) or not value:
                reasons.append(f'{rid} 的 {field} 必须是非空数组')

    missing = [item for item in expected if item not in seen]
    if missing:
        reasons.append(f'覆盖表漏掉了：{", ".join(missing)}')
    return reasons
